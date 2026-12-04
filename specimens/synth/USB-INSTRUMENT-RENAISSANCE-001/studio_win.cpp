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
#include "speech.hpp"
#include "setup.hpp"
#include <future>

using namespace instrument;
namespace {
constexpr unsigned chunk=480, queue_count=4;
constexpr UINT service_id=1;
constexpr int ID_ENGINE=101,ID_PATCH=102,ID_MIDI=103,ID_GAIN=104,ID_MOD=105,
 ID_PANIC=106,ID_RECORD=107,ID_STATUS=108,ID_TRIM=109,ID_SAVE=110,ID_LOAD=111,ID_SPEECH=112,ID_TEXT=113,ID_VOICE=114,ID_PHONES=115,ID_PITCH=116,ID_FX=120;
constexpr int piano_x=18,piano_y=384,key_width=32,key_height=112,key_count=24;
Graph& g=Graph::instance();
HWND window,engines,patches,midi_list,gain_slider,mod_slider,status,record_button,trim_slider,voice_text,voice_engine,voice_phones,voice_pitch;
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
std::string error,last_record,voice_status;
std::future<VoiceClip> voice_job;
std::vector<int16_t> voice_pcm;
size_t voice_pos=0;
uint64_t voice_serial=0,job_serial=0,job_epoch=0;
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
 ++voice_serial;voice_pcm.clear();voice_pos=0;voice_status.clear();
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
 for(unsigned i=0;i<chunk;i+=96){
   std::array<int16_t,192> voice{};
   const int16_t* input=nullptr;
   if(voice_pos<voice_pcm.size()){
     auto n=std::min(voice.size(),voice_pcm.size()-voice_pos);
     std::copy_n(voice_pcm.data()+voice_pos,n,voice.data());voice_pos+=n;input=voice.data();
   }
   if(!g.render(epoch,input,b.samples.data()+2*i,96))return false;
 }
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
 g.trim(epoch,float(SendMessage(trim_slider,TBM_GETPOS,0,0)));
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
void launch_voice(){
 if(voice_job.valid()){voice_status="Voice job busy";return;}
 char txt[96]{};GetWindowTextA(voice_text,txt,sizeof(txt));
 int v=selected(voice_engine);if(v<0)return;
 bool phonemes=SendMessage(voice_phones,BM_GETCHECK,0,0)==BST_CHECKED;
 int cents=int(SendMessage(voice_pitch,TBM_GETPOS,0,0));
 job_serial=++voice_serial;job_epoch=epoch;voice_status="Generating voice";
 try {voice_job=std::async(std::launch::async,[v,s=std::string(txt),phonemes,cents](){return make_voice(unsigned(v),s,phonemes,cents);});}
 catch(...){voice_status="Voice worker launch failed";}
}
void service(){
 if(voice_job.valid()&&voice_job.wait_for(std::chrono::seconds(0))==std::future_status::ready){
   try{
     auto clip=voice_job.get();
     if(job_serial==voice_serial&&job_epoch==epoch){
       if(clip.error.empty()){voice_pcm=std::move(clip.stereo);voice_pos=0;voice_status="Voice ready";}
       else voice_status=clip.error;
     }
   }catch(...){voice_status="Voice worker failed";}
 }
 if(audio&&!audio_failed){
   unsigned done=0;for(auto&b:buffers)if(b.h.dwFlags&WHDR_DONE)++done;
   if(done==queue_count)++late;
   for(auto&b:buffers)if(b.h.dwFlags&WHDR_DONE)if(!queue_buffer(b)){
      audio_failed=true;error="Playback write failed";close_audio();break;
   }
 }
 if(recording&&recorded.size()>=record_limit)save_record();
 auto d=g.diagnostics();char s[300];
 std::snprintf(s,sizeof(s),"%.2f peak | %u voices | %llu pre-FX / %llu post-FX clips | %.1f us max / 10 ms fill | %u empty queue observations | %u write errors",
 double(d.peak),d.voices,(unsigned long long)d.clipped,(unsigned long long)d.post_clipped,max_us,late,audio_errors);
 std::string report=audio_failed?error:s;if(!last_record.empty())report+=" | "+last_record;if(!voice_status.empty())report+=" | "+voice_status;SetWindowTextA(status,report.c_str());
}
int key_for(WPARAM vk){const char* mapping="ZSXDCVGBHNJMQ2W3ER5T6Y7U";for(int i=0;i<key_count;++i){char c=mapping[i];if(vk==WPARAM(c))return i;}return -1;}
void save_setup(){
 Setup s;s.engine=selected(engines);s.patch=selected(patches);s.gain=int(SendMessage(gain_slider,TBM_GETPOS,0,0));s.mod=int(SendMessage(mod_slider,TBM_GETPOS,0,0));s.trim=int(SendMessage(trim_slider,TBM_GETPOS,0,0));for(unsigned i=0;i<fx_count;++i)s.fx[i]=selected(effects[i]);
 std::ofstream f("instrument-setup.tmp",std::ios::trunc);bool ok=write_setup(f,s);f.close();
 if(ok&&f&&MoveFileExA("instrument-setup.tmp","instrument-setup.txt",MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH))last_record="Saved instrument-setup.txt";else last_record="Setup save failed";
}
void load_setup(){
 std::ifstream f("instrument-setup.txt");Setup s;if(!read_setup(f,s)){last_record="Setup missing or invalid";return;}
 select(engines,unsigned(s.engine));rebuild_patches();select(patches,unsigned(s.patch));SendMessage(gain_slider,TBM_SETPOS,TRUE,s.gain);SendMessage(mod_slider,TBM_SETPOS,TRUE,s.mod);SendMessage(trim_slider,TBM_SETPOS,TRUE,s.trim);
 for(unsigned i=0;i<fx_count;++i)select(effects[i],unsigned(s.fx[i]));restart();last_record="Loaded instrument-setup.txt";
}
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
   label("Pre-FX gain",270,72,130);label("Modulation CC1",520,72,180);
   gain_slider=widget(TRACKBAR_CLASSA,"",TBS_HORZ|TBS_NOTICKS,270,94,230,33,ID_GAIN);
   mod_slider=widget(TRACKBAR_CLASSA,"",TBS_HORZ|TBS_NOTICKS,520,94,230,33,ID_MOD);
   SendMessage(gain_slider,TBM_SETRANGE,TRUE,MAKELONG(0,100));SendMessage(gain_slider,TBM_SETPOS,TRUE,75);
   SendMessage(mod_slider,TBM_SETRANGE,TRUE,MAKELONG(0,127));SendMessage(mod_slider,TBM_SETPOS,TRUE,0);
   for(unsigned i=0;i<fx_count;++i){int x=18+int(i)*194;label(Graph::effect_name(i),x,138,184);
     effects[i]=widget("COMBOBOX","",CBS_DROPDOWNLIST|WS_VSCROLL,x,160,184,190,ID_FX+int(i));
     add(effects[i],"Off");for(unsigned p=0;p<3;++p)add(effects[i],Graph::effect_preset(i,p));select(effects[i],0);}
   widget("BUTTON","Panic / all sound off",BS_PUSHBUTTON,18,204,190,28,ID_PANIC);
   record_button=widget("BUTTON","Record 30 s",BS_PUSHBUTTON,218,204,160,28,ID_RECORD);
   widget("BUTTON","Save setup",BS_PUSHBUTTON,390,204,100,28,ID_SAVE);widget("BUTTON","Load setup",BS_PUSHBUTTON,500,204,100,28,ID_LOAD);
   label("Post-FX trim (1–8x)",612,194,180);trim_slider=widget(TRACKBAR_CLASSA,"",TBS_HORZ|TBS_NOTICKS,612,213,170,30,ID_TRIM);
   SendMessage(trim_slider,TBM_SETRANGE,TRUE,MAKELONG(1,8));SendMessage(trim_slider,TBM_SETPOS,TRUE,1);
   label("Speech / vocal phrase (max 95 chars, 6 s)",18,250,400);
   voice_text=widget("EDIT","Machine voice",WS_BORDER|ES_AUTOHSCROLL,18,272,490,25,ID_TEXT);SendMessage(voice_text,EM_SETLIMITTEXT,95,0);
   voice_engine=widget("COMBOBOX","",CBS_DROPDOWNLIST,520,272,155,100,ID_VOICE);add(voice_engine,"MICROVOX");add(voice_engine,"LPC-SPEAK");select(voice_engine,0);
   widget("BUTTON","Speak",BS_PUSHBUTTON,684,272,100,25,ID_SPEECH);
   voice_phones=widget("BUTTON","Phonemes (e.g. AH1 M IY1)",BS_AUTOCHECKBOX,18,307,250,24,ID_PHONES);
   label("Voice pitch: -12 to +12 semitones",285,302,290);voice_pitch=widget(TRACKBAR_CLASSA,"",TBS_HORZ|TBS_NOTICKS,560,302,222,32,ID_PITCH);SendMessage(voice_pitch,TBM_SETRANGE,TRUE,MAKELONG(-1200,1200));SendMessage(voice_pitch,TBM_SETPOS,TRUE,0);
   label("Play with mouse or QWERTY: Z S X D C V G B H N J M, Q 2 W 3 E R 5 T 6 Y 7 U",18,354,770);
   status=widget("STATIC","",0,18,510,770,64,ID_STATUS);
   recorded.reserve(record_limit);restart();SetTimer(h,service_id,5,nullptr);return 0;}
 case WM_COMMAND:{
   int id=LOWORD(w),notification=HIWORD(w);
   if(notification==CBN_SELCHANGE){
     if(id==ID_ENGINE){rebuild_patches();restart();}
     else if(id==ID_PATCH)restart();
     else if(id==ID_MIDI)change_midi();
     else if(id>=ID_FX&&id<ID_FX+int(fx_count)){unsigned i=unsigned(id-ID_FX);int p=selected(effects[i]);g.effect(epoch,i,p>0,unsigned(std::max(0,p-1)));}
   }else if(notification==BN_CLICKED&&id==ID_PANIC)panic();
   else if(notification==BN_CLICKED&&id==ID_SAVE)save_setup();
   else if(notification==BN_CLICKED&&id==ID_LOAD)load_setup();
   else if(notification==BN_CLICKED&&id==ID_SPEECH)launch_voice();
   else if(notification==BN_CLICKED&&id==ID_RECORD){if(recording)save_record();else{recorded.clear();recording=true;SetWindowTextA(record_button,"Stop and save WAV");}}
   return 0;}
 case WM_HSCROLL:
   if(HWND(l)==gain_slider)g.gain(epoch,float(SendMessage(gain_slider,TBM_GETPOS,0,0))/100.f);
   if(HWND(l)==trim_slider)g.trim(epoch,float(SendMessage(trim_slider,TBM_GETPOS,0,0)));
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
         if(a==120)panic();else {release_keys();held.fill(0);midi_notes.fill(false);g.midi(epoch,st,a,b);}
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
 CW_USEDEFAULT,CW_USEDEFAULT,820,620,nullptr,nullptr,instance,nullptr);
 if(!h)return 1;ShowWindow(h,show);UpdateWindow(h);
 MSG msg;while(GetMessage(&msg,nullptr,0,0)>0){
   if(msg.message==WM_KEYDOWN||msg.message==WM_KEYUP){
     int k=key_for(msg.wParam);
     if(k>=0&&((msg.message==WM_KEYUP&&keys[unsigned(k)])||(GetFocus()!=voice_text&&!(GetKeyState(VK_CONTROL)&0x8000)&&!(GetKeyState(VK_MENU)&0x8000)))){
       bool down=msg.message==WM_KEYDOWN;if(keys[unsigned(k)]!=down){keys[unsigned(k)]=down;if(down)note_on(48+unsigned(k));else note_off(48+unsigned(k));InvalidateRect(h,nullptr,FALSE);}continue;
     }
   }
   TranslateMessage(&msg);DispatchMessage(&msg);
 }
 return 0;
}
