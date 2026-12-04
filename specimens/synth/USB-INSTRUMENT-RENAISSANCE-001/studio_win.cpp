#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <windowsx.h>
#include <mmsystem.h>
#include <commctrl.h>
#include <array>
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <string>
#include <vector>
#include "graph.hpp"
#include "wav.hpp"

using namespace instrument;
namespace {
constexpr unsigned chunk=480, queue_count=4;
constexpr UINT service_id=1;
constexpr int ID_ENGINE=101,ID_PATCH=102,ID_MIDI=103,ID_GAIN=104,ID_MOD=105,
 ID_PANIC=106,ID_RECORD=107,ID_STATUS=108,ID_FX=120;
constexpr int piano_x=18,piano_y=274,key_width=32,key_height=112,key_count=24;
Graph& g=Graph::instance();
HWND window,engines,patches,midi_list,gain_slider,mod_slider,status,record_button;
std::array<HWND,fx_count> effects{};
HWAVEOUT audio=nullptr;
HMIDIIN midi=nullptr;
struct Buffer{WAVEHDR h{};std::array<int16_t,chunk*2> samples{};};
std::array<Buffer,queue_count> buffers{};
std::array<bool,key_count> keys{};
std::array<unsigned,128> held{};
std::array<bool,128> midi_notes{};
int mouse=-1;
uint64_t epoch=0;
bool recording=false, audio_failed=false;
std::vector<int16_t> recorded;
constexpr size_t record_limit=30u*48000u*2u;
unsigned late=0, audio_errors=0;
double max_us=0;
std::string error,last_record;
void close_midi();
void change_midi();
HWND widget(const char* cls,const char* name,DWORD style,int x,int y,int w,int h,int id){
 HWND child=CreateWindowExA(0,cls,name,WS_CHILD|WS_VISIBLE|style,x,y,w,h,window,
 reinterpret_cast<HMENU>(INT_PTR(id)),GetModuleHandle(nullptr),nullptr);
 SendMessage(child,WM_SETFONT,WPARAM(GetStockObject(DEFAULT_GUI_FONT)),TRUE);return child;
}
void label(const char* t,int x,int y,int w){widget("STATIC",t,0,x,y,w,21,0);}
int selected(HWND h){return int(SendMessage(h,CB_GETCURSEL,0,0));}
void add(HWND h,const char* s){SendMessageA(h,CB_ADDSTRING,0,LPARAM(s));}
void select(HWND h,unsigned index){SendMessage(h,CB_SETCURSEL,index,0);}
void note_on(unsigned n,unsigned v=100){if(n<128&&held[n]++==0)g.midi(epoch,0x90,uint8_t(n),uint8_t(v));}
void note_off(unsigned n){if(n<128&&held[n]&&--held[n]==0)g.midi(epoch,0x80,uint8_t(n),0);}
void release_keys(){
 for(unsigned i=0;i<keys.size();++i)if(keys[i]){keys[i]=false;note_off(48+i);}
 if(mouse>=0){note_off(48+unsigned(mouse));mouse=-1;}
 if(GetCapture()==window)ReleaseCapture();
 InvalidateRect(window,nullptr,FALSE);
}
void panic(){
 release_keys();held.fill(0);midi_notes.fill(false);g.midi(epoch,0xb0,120,0);
}
void save_record(){
 if(!recording)return;
 recording=false;SetWindowTextA(record_button,"Record 30 s");
 if(recorded.empty())return;
 // Explicit local save path; refuse to overwrite an existing recording.
 char path[96];SYSTEMTIME t;GetLocalTime(&t);
 std::snprintf(path,sizeof(path),"instrument-%04u%02u%02u-%02u%02u%02u-%03u.wav",
 unsigned(t.wYear),unsigned(t.wMonth),unsigned(t.wDay),unsigned(t.wHour),
 unsigned(t.wMinute),unsigned(t.wSecond),unsigned(t.wMilliseconds));
 DWORD a=GetFileAttributesA(path);
 if(a!=INVALID_FILE_ATTRIBUTES||GetLastError()!=ERROR_FILE_NOT_FOUND||
    !write_wav(path,recorded))last_record="WAV save failed";
 else last_record=std::string("Saved ")+path;
 recorded.clear();
}
void close_audio(){
 if(audio){
   waveOutReset(audio);
   for(auto&b:buffers)if(b.h.dwFlags&WHDR_PREPARED)waveOutUnprepareHeader(audio,&b.h,sizeof(b.h));
   waveOutClose(audio);audio=nullptr;
 }
}
bool open_audio(){
 WAVEFORMATEX f{};f.wFormatTag=WAVE_FORMAT_PCM;f.nChannels=2;f.nSamplesPerSec=48000;
 f.wBitsPerSample=16;f.nBlockAlign=4;f.nAvgBytesPerSec=192000;
 if(waveOutOpen(&audio,WAVE_MAPPER,&f,0,0,CALLBACK_NULL)!=MMSYSERR_NOERROR){
   audio=nullptr;error="48 kHz stereo playback could not open";return false;
 }
 for(auto&b:buffers){
   b.h={};b.h.lpData=reinterpret_cast<LPSTR>(b.samples.data());b.h.dwBufferLength=DWORD(b.samples.size()*2);
   if(waveOutPrepareHeader(audio,&b.h,sizeof(b.h))!=MMSYSERR_NOERROR){close_audio();error="waveOut prepare failed";return false;}
 }
 return true;
}
bool queue_buffer(Buffer& b){
 auto start=std::chrono::steady_clock::now();
 for(unsigned i=0;i<chunk;i+=96)if(!g.render(epoch,nullptr,b.samples.data()+2*i,96))return false;
 max_us=std::max(max_us,std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-start).count());
 if(recording&&recorded.size()<record_limit){
   auto count=std::min(b.samples.size(),record_limit-recorded.size());
   recorded.insert(recorded.end(),b.samples.begin(),b.samples.begin()+count);
 }
 if(waveOutWrite(audio,&b.h,sizeof(b.h))!=MMSYSERR_NOERROR){++audio_errors;return false;}
 return true;
}
void apply_controls(){
 g.gain(epoch,float(SendMessage(gain_slider,TBM_GETPOS,0,0))/100.f);
 g.midi(epoch,0xb0,1,uint8_t(SendMessage(mod_slider,TBM_GETPOS,0,0)));
 for(unsigned i=0;i<fx_count;++i){int p=selected(effects[i]);g.effect(epoch,i,p>0,unsigned(std::max(0,p-1)));}
}
void restart(){
 panic();close_midi();close_audio();
 if(recording)save_record();
 if(epoch)g.stop(epoch);
 ++epoch;
 int e=selected(engines),p=selected(patches);
 if(e<0||p<0||!g.start(epoch,e,unsigned(p))){error="Invalid instrument selection";audio_failed=true;return;}
 apply_controls();late=audio_errors=0;max_us=0;error.clear();
 audio_failed=!open_audio();
 if(!audio_failed)for(auto&b:buffers)if(!queue_buffer(b)){audio_failed=true;error="Initial playback write failed";close_audio();break;}
 change_midi();
}
void rebuild_patches(){
 SendMessage(patches,CB_RESETCONTENT,0,0);int e=selected(engines);
 if(e<0)return;
 for(unsigned p=0;p<Graph::info(unsigned(e)).presets;++p)add(patches,Graph::preset_name(unsigned(e),p));
 select(patches,0);
}
void close_midi(){
 if(midi){midiInStop(midi);midiInReset(midi);midiInClose(midi);midi=nullptr;}
 // Discard already-posted old-device MIDI messages before reopening, even
 // when the driver reuses the same handle. All messages are on this owner thread.
 MSG msg;while(PeekMessage(&msg,window,MM_MIM_DATA,MM_MIM_LONGERROR,PM_REMOVE)){}
}
void change_midi(){
 panic();close_midi();int i=selected(midi_list);
 if(i<=0)return;
 if(midiInOpen(&midi,UINT(i-1),DWORD_PTR(window),0,CALLBACK_WINDOW)!=MMSYSERR_NOERROR){
   midi=nullptr;select(midi_list,0);MessageBoxA(window,"MIDI input open failed.","MIDI",MB_OK|MB_ICONERROR);return;
 }
 if(midiInStart(midi)!=MMSYSERR_NOERROR){close_midi();select(midi_list,0);}
}
void service(){
 if(audio&&!audio_failed){
   unsigned done=0;for(auto&b:buffers)if(b.h.dwFlags&WHDR_DONE)++done;
   if(done==queue_count)++late;
   for(auto&b:buffers)if(b.h.dwFlags&WHDR_DONE)if(!queue_buffer(b)){
      audio_failed=true;error="Playback write failed";close_audio();break;
   }
 }
 if(recording&&recorded.size()>=record_limit)save_record();
 auto d=g.diagnostics();char s[300];
 std::snprintf(s,sizeof(s),"%.2f peak | %u voices | %llu pre-FX clips | %.1f us max / 10 ms fill | %u empty queue observations | %u write errors",
 double(d.peak),d.voices,(unsigned long long)d.clipped,max_us,late,audio_errors);
 std::string report=audio_failed?error:s;if(!last_record.empty())report+=" | "+last_record;SetWindowTextA(status,report.c_str());
}
int key_for(WPARAM vk){const char* mapping="ZSXDCVGBHNJMQ2W3ER5T6Y7U";for(int i=0;i<key_count;++i){char c=mapping[i];if(vk==WPARAM(c))return i;}return -1;}
void paint(){
 PAINTSTRUCT ps;HDC dc=BeginPaint(window,&ps);
 for(int i=0;i<key_count;++i){
   RECT r{piano_x+i*key_width,piano_y,piano_x+(i+1)*key_width-1,piano_y+key_height};
   int pc=i%12;bool sharp=pc==1||pc==3||pc==6||pc==8||pc==10;
   HBRUSH b=CreateSolidBrush((keys[i]||mouse==i)?RGB(88,166,220):sharp?RGB(52,58,66):RGB(240,242,245));
   FillRect(dc,&r,b);DeleteObject(b);
   SetBkMode(dc,TRANSPARENT);SetTextColor(dc,sharp?RGB(255,255,255):RGB(20,20,20));
   const char* names[]={"C","C#","D","D#","E","F","F#","G","G#","A","A#","B"};
   DrawTextA(dc,names[pc],-1,&r,DT_CENTER|DT_BOTTOM|DT_SINGLELINE);
 }
 EndPaint(window,&ps);
}
LRESULT CALLBACK proc(HWND h,UINT m,WPARAM w,LPARAM l){
 switch(m){
 case WM_CREATE:{
   window=h;label("Instrument",18,12,160);label("Native patch",270,12,160);
   engines=widget("COMBOBOX","",CBS_DROPDOWNLIST|WS_VSCROLL,18,34,238,280,ID_ENGINE);
   patches=widget("COMBOBOX","",CBS_DROPDOWNLIST|WS_VSCROLL,270,34,280,280,ID_PATCH);
   for(unsigned e=0;e<engine_count;++e)add(engines,Graph::info(e).name);
   select(engines,0);rebuild_patches();
   label("MIDI input (channel 1)",18,72,230);
   midi_list=widget("COMBOBOX","",CBS_DROPDOWNLIST|WS_VSCROLL,18,94,238,280,ID_MIDI);add(midi_list,"None");
   for(UINT i=0;i<midiInGetNumDevs();++i){MIDIINCAPSA caps{};if(midiInGetDevCapsA(i,&caps,sizeof(caps))==MMSYSERR_NOERROR)add(midi_list,caps.szPname);else add(midi_list,"Unavailable input");}
   select(midi_list,0);
   label("Output gain",270,72,130);label("Modulation CC1",520,72,180);
   gain_slider=widget(TRACKBAR_CLASSA,"",TBS_HORZ|TBS_NOTICKS,270,94,230,33,ID_GAIN);
   mod_slider=widget(TRACKBAR_CLASSA,"",TBS_HORZ|TBS_NOTICKS,520,94,230,33,ID_MOD);
   SendMessage(gain_slider,TBM_SETRANGE,TRUE,MAKELONG(0,100));SendMessage(gain_slider,TBM_SETPOS,TRUE,75);
   SendMessage(mod_slider,TBM_SETRANGE,TRUE,MAKELONG(0,127));SendMessage(mod_slider,TBM_SETPOS,TRUE,0);
   for(unsigned i=0;i<fx_count;++i){int x=18+int(i)*194;label(Graph::effect_name(i),x,138,184);
     effects[i]=widget("COMBOBOX","",CBS_DROPDOWNLIST|WS_VSCROLL,x,160,184,190,ID_FX+int(i));
     add(effects[i],"Off");for(unsigned p=0;p<3;++p)add(effects[i],Graph::effect_preset(i,p));select(effects[i],0);}
   widget("BUTTON","Panic / all sound off",BS_PUSHBUTTON,18,204,190,28,ID_PANIC);
   record_button=widget("BUTTON","Record 30 s",BS_PUSHBUTTON,218,204,160,28,ID_RECORD);
   label("Play with mouse or QWERTY: Z S X D C V G B H N J M, Q 2 W 3 E R 5 T 6 Y 7 U",18,246,770);
   status=widget("STATIC","",0,18,400,770,42,ID_STATUS);
   recorded.reserve(record_limit);restart();SetTimer(h,service_id,5,nullptr);return 0;}
 case WM_COMMAND:{
   int id=LOWORD(w),notification=HIWORD(w);
   if(notification==CBN_SELCHANGE){
     if(id==ID_ENGINE){rebuild_patches();restart();}
     else if(id==ID_PATCH)restart();
     else if(id==ID_MIDI)change_midi();
     else if(id>=ID_FX&&id<ID_FX+int(fx_count)){unsigned i=unsigned(id-ID_FX);int p=selected(effects[i]);g.effect(epoch,i,p>0,unsigned(std::max(0,p-1)));}
   }else if(notification==BN_CLICKED&&id==ID_PANIC)panic();
   else if(notification==BN_CLICKED&&id==ID_RECORD){if(recording)save_record();else{recorded.clear();recording=true;SetWindowTextA(record_button,"Stop and save WAV");}}
   return 0;}
 case WM_HSCROLL:
   if(HWND(l)==gain_slider)g.gain(epoch,float(SendMessage(gain_slider,TBM_GETPOS,0,0))/100.f);
   if(HWND(l)==mod_slider)g.midi(epoch,0xb0,1,uint8_t(SendMessage(mod_slider,TBM_GETPOS,0,0)));
   return 0;
 case MM_MIM_DATA:
   if(midi&&HMIDIIN(w)==midi){
     auto p=DWORD_PTR(l);uint8_t st=uint8_t(p),a=uint8_t(p>>8),b=uint8_t(p>>16);
     if((st&15)==0&&a<128&&b<128){
       unsigned kind=st&0xf0;
       if(kind==0x90&&b){
         if(!midi_notes[a]){midi_notes[a]=true;note_on(a,b);}
         else if(held[a]==1)g.midi(epoch,st,a,b);
       }else if(kind==0x80||(kind==0x90&&!b)){
         if(midi_notes[a]){midi_notes[a]=false;note_off(a);}
       }else if(kind==0xb0&&(a==120||a==123)){
         release_keys();held.fill(0);midi_notes.fill(false);g.midi(epoch,st,a,b);
       }else g.midi(epoch,st,a,b);
     }
   }return 0;
 case WM_TIMER:if(w==service_id)service();return 0;
 case WM_LBUTTONDOWN:{int x=GET_X_LPARAM(l),y=GET_Y_LPARAM(l);
   if(x>=piano_x&&x<piano_x+key_count*key_width&&y>=piano_y&&y<piano_y+key_height){
     mouse=(x-piano_x)/key_width;SetCapture(h);note_on(48+unsigned(mouse));InvalidateRect(h,nullptr,FALSE);
   }return 0;}
 case WM_LBUTTONUP:case WM_CAPTURECHANGED:
   if(mouse>=0){note_off(48+unsigned(mouse));mouse=-1;if(GetCapture()==h)ReleaseCapture();InvalidateRect(h,nullptr,FALSE);}return 0;
 case WM_ACTIVATEAPP:if(!w)panic();return 0;
 case WM_PAINT:paint();return 0;
 case WM_DESTROY:KillTimer(h,service_id);close_midi();panic();close_audio();g.stop(epoch);if(recording)save_record();PostQuitMessage(0);return 0;
 default:return DefWindowProcA(h,m,w,l);
 }
}
}
int WINAPI WinMain(HINSTANCE instance,HINSTANCE,LPSTR,int show){
 INITCOMMONCONTROLSEX common{sizeof(common),ICC_BAR_CLASSES};InitCommonControlsEx(&common);
 WNDCLASSA wc{};wc.lpfnWndProc=proc;wc.hInstance=instance;wc.lpszClassName="USBInstrumentStudio";
 wc.hCursor=LoadCursor(nullptr,IDC_ARROW);wc.hbrBackground=HBRUSH(COLOR_WINDOW+1);
 if(!RegisterClassA(&wc))return 1;
 HWND h=CreateWindowA(wc.lpszClassName,"USB Instrument Studio — Native DSP",WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU|WS_MINIMIZEBOX,
 CW_USEDEFAULT,CW_USEDEFAULT,820,500,nullptr,nullptr,instance,nullptr);
 if(!h)return 1;ShowWindow(h,show);UpdateWindow(h);
 MSG msg;while(GetMessage(&msg,nullptr,0,0)>0){
   if(msg.message==WM_KEYDOWN||msg.message==WM_KEYUP){
     int k=key_for(msg.wParam);
     if(k>=0&&(msg.message==WM_KEYUP||(!(GetKeyState(VK_CONTROL)&0x8000)&&!(GetKeyState(VK_MENU)&0x8000)))){
       bool down=msg.message==WM_KEYDOWN;if(keys[unsigned(k)]!=down){keys[unsigned(k)]=down;if(down)note_on(48+unsigned(k));else note_off(48+unsigned(k));InvalidateRect(h,nullptr,FALSE);}continue;
     }
   }
   TranslateMessage(&msg);DispatchMessage(&msg);
 }
 return 0;
}
