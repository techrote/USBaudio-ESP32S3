#include "tts_frontend.h"

#include <ctype.h>
#include <string.h>

static const char *const phone_names[TTS_PHONE_COUNT] = {
    "PAU","AA","AE","AH","AO","AW","AY","B","CH","D","DH","EH","ER","EY",
    "F","G","HH","IH","IY","JH","K","L","M","N","NG","OW","OY","P","R","S",
    "SH","T","TH","UH","UW","V","W","Y","Z","ZH"
};

const char *tts_phone_name(tts_phone_t phone) {
    return (phone >= 0 && phone < TTS_PHONE_COUNT) ? phone_names[phone] : "?";
}

bool tts_phone_is_vowel(tts_phone_t p) {
    switch (p) {
    case TTS_AA: case TTS_AE: case TTS_AH: case TTS_AO: case TTS_AW: case TTS_AY:
    case TTS_EH: case TTS_ER: case TTS_EY: case TTS_IH: case TTS_IY:
    case TTS_OW: case TTS_OY: case TTS_UH: case TTS_UW: return true;
    default: return false;
    }
}

void tts_plan_clear(tts_plan_t *plan) {
    if (plan) memset(plan, 0, sizeof(*plan));
}

static uint16_t default_duration(tts_phone_t p) {
    if (p == TTS_PAUSE) return 90;
    if (tts_phone_is_vowel(p)) return 118;
    switch (p) {
    case TTS_P: case TTS_B: case TTS_T: case TTS_D: case TTS_K: case TTS_G: return 58;
    case TTS_CH: case TTS_JH: return 82;
    case TTS_F: case TTS_V: case TTS_S: case TTS_Z: case TTS_SH: case TTS_ZH:
    case TTS_TH: case TTS_DH: case TTS_HH: return 92;
    case TTS_M: case TTS_N: case TTS_NG: case TTS_L: case TTS_R: case TTS_W: case TTS_Y: return 86;
    default: return 74;
    }
}

static tts_parse_result_t emit(tts_plan_t *p, tts_phone_t phone, unsigned stress, int pitch) {
    if (!p || phone < 0 || phone >= TTS_PHONE_COUNT) return TTS_PARSE_BAD_ARGUMENT;
    if (p->count >= TTS_MAX_UNITS) return TTS_PARSE_TOO_MANY_UNITS;
    if (stress > 2) stress = 2;
    if (pitch < -8) pitch = -8;
    if (pitch > 8) pitch = 8;
    p->units[p->count++] = (tts_unit_t){(uint8_t)phone,(uint8_t)stress,default_duration(phone),(int8_t)pitch};
    return TTS_PARSE_OK;
}

static void emphasize_last(tts_plan_t *p, int pitch, bool stress) {
    unsigned touched = 0;
    for (int i = (int)p->count - 1; i >= 0 && touched < 3; --i) {
        if (p->units[i].phone == TTS_PAUSE) continue;
        p->units[i].pitch_step = (int8_t)pitch;
        if (stress && tts_phone_is_vowel((tts_phone_t)p->units[i].phone)) p->units[i].stress = 2;
        ++touched;
    }
}

static tts_parse_result_t pause_ms(tts_plan_t *p, uint16_t ms) {
    if (p->count && p->units[p->count-1].phone == TTS_PAUSE) {
        if (ms > p->units[p->count-1].duration_ms) p->units[p->count-1].duration_ms = ms;
        return TTS_PARSE_OK;
    }
    tts_parse_result_t r = emit(p,TTS_PAUSE,0,0);
    if (r == TTS_PARSE_OK) p->units[p->count-1].duration_ms = ms;
    return r;
}

static bool isv(char c) {
    c=(char)tolower((unsigned char)c);
    return c=='a'||c=='e'||c=='i'||c=='o'||c=='u'||c=='y';
}

static tts_parse_result_t emit_word(tts_plan_t *p, const char *w, size_t n) {
    bool stressed = false;
    for (size_t i=0;i<n;) {
        char c=(char)tolower((unsigned char)w[i]);
        char n1=(i+1<n)?(char)tolower((unsigned char)w[i+1]):0;
        char n2=(i+2<n)?(char)tolower((unsigned char)w[i+2]):0;
        char n3=(i+3<n)?(char)tolower((unsigned char)w[i+3]):0;
        tts_phone_t out[3]; unsigned outn=0; size_t adv=1;

        if (i==0 && c=='k' && n1=='n') { out[outn++]=TTS_N; adv=2; }
        else if (i==0 && c=='w' && n1=='r') { out[outn++]=TTS_R; adv=2; }
        else if (c=='t'&&n1=='i'&&n2=='o'&&n3=='n') { out[outn++]=TTS_SH; out[outn++]=TTS_AH; out[outn++]=TTS_N; adv=4; }
        else if (c=='t'&&n1=='h') { out[outn++]=TTS_TH; adv=2; }
        else if (c=='s'&&n1=='h') { out[outn++]=TTS_SH; adv=2; }
        else if (c=='c'&&n1=='h') { out[outn++]=TTS_CH; adv=2; }
        else if (c=='p'&&n1=='h') { out[outn++]=TTS_F; adv=2; }
        else if (c=='n'&&n1=='g') { out[outn++]=TTS_NG; adv=2; }
        else if (c=='q'&&n1=='u') { out[outn++]=TTS_K; out[outn++]=TTS_W; adv=2; }
        else if ((c=='e'&&n1=='e')||(c=='e'&&n1=='a')) { out[outn++]=TTS_IY; adv=2; }
        else if (c=='o'&&n1=='o') { out[outn++]=TTS_UW; adv=2; }
        else if ((c=='a'&&n1=='i')||(c=='a'&&n1=='y')) { out[outn++]=TTS_EY; adv=2; }
        else if ((c=='o'&&n1=='i')||(c=='o'&&n1=='y')) { out[outn++]=TTS_OY; adv=2; }
        else if ((c=='o'&&n1=='u')||(c=='o'&&n1=='w')) { out[outn++]=TTS_AW; adv=2; }
        else if (c=='a'&&n1=='r') { out[outn++]=TTS_AA; out[outn++]=TTS_R; adv=2; }
        else if ((c=='e'||c=='i'||c=='u')&&n1=='r') { out[outn++]=TTS_ER; adv=2; }
        else if (c=='o'&&n1=='r') { out[outn++]=TTS_AO; out[outn++]=TTS_R; adv=2; }
        else if (c=='c'&&n1=='k') { out[outn++]=TTS_K; adv=2; }
        else if (c=='w'&&n1=='h') { out[outn++]=TTS_W; adv=2; }
        else if (c=='g'&&n1=='h'&&i+2==n) { adv=2; }
        else {
            switch (c) {
            case 'a': out[outn++]=(i+1==n)?TTS_AH:TTS_AE; break;
            case 'b': out[outn++]=TTS_B; break;
            case 'c': out[outn++]=(n1=='e'||n1=='i'||n1=='y')?TTS_S:TTS_K; break;
            case 'd': out[outn++]=TTS_D; break;
            case 'e': if (!(i+1==n && n>2)) out[outn++]=TTS_EH; break;
            case 'f': out[outn++]=TTS_F; break;
            case 'g': out[outn++]=(n1=='e'||n1=='i'||n1=='y')?TTS_JH:TTS_G; break;
            case 'h': out[outn++]=TTS_HH; break;
            case 'i': out[outn++]=TTS_IH; break;
            case 'j': out[outn++]=TTS_JH; break;
            case 'k': out[outn++]=TTS_K; break;
            case 'l': out[outn++]=TTS_L; break;
            case 'm': out[outn++]=TTS_M; break;
            case 'n': out[outn++]=TTS_N; break;
            case 'o': out[outn++]=TTS_OW; break;
            case 'p': out[outn++]=TTS_P; break;
            case 'q': out[outn++]=TTS_K; break;
            case 'r': out[outn++]=TTS_R; break;
            case 's': out[outn++]=(i>0&&i+1<n&&isv(w[i-1])&&isv(n1))?TTS_Z:TTS_S; break;
            case 't': out[outn++]=TTS_T; break;
            case 'u': out[outn++]=TTS_AH; break;
            case 'v': out[outn++]=TTS_V; break;
            case 'w': out[outn++]=TTS_W; break;
            case 'x': out[outn++]=TTS_K; out[outn++]=TTS_S; break;
            case 'y': out[outn++]=(i==0)?TTS_Y:TTS_IY; break;
            case 'z': out[outn++]=TTS_Z; break;
            case '\'': break;
            default: return TTS_PARSE_BAD_CHARACTER;
            }
        }
        for (unsigned k=0;k<outn;++k) {
            unsigned stress = 0;
            if (tts_phone_is_vowel(out[k]) && !stressed) { stress=1; stressed=true; }
            tts_parse_result_t r=emit(p,out[k],stress,stress?1:0);
            if (r!=TTS_PARSE_OK) return r;
        }
        i+=adv;
    }
    return TTS_PARSE_OK;
}

static const char *digit_word(char c) {
    static const char *const words[10]={"zero","one","two","three","four","five","six","seven","eight","nine"};
    return (c>='0'&&c<='9')?words[c-'0']:NULL;
}

tts_parse_result_t tts_plan_text(tts_plan_t *plan, const char *text) {
    if (!plan || !text) return TTS_PARSE_BAD_ARGUMENT;
    tts_plan_clear(plan);
    size_t len=strnlen(text,TTS_MAX_TEXT+1u);
    if (len==0) return TTS_PARSE_EMPTY;
    if (len>TTS_MAX_TEXT) return TTS_PARSE_TOO_LONG;
    plan->source_chars=(uint16_t)len;
    char word[64]; size_t wn=0;
    for (size_t i=0;i<=len;++i) {
        unsigned char uc=(i<len)?(unsigned char)text[i]:0;
        bool letter=(uc && (isalpha(uc)||uc=='\''));
        if (letter) {
            if (wn+1>=sizeof(word)) return TTS_PARSE_TOO_LONG;
            word[wn++]=(char)uc;
            continue;
        }
        if (wn) {
            tts_parse_result_t r=emit_word(plan,word,wn); wn=0;
            if (r!=TTS_PARSE_OK) return r;
            if (uc && (isalnum(uc)||isspace(uc))) { r=pause_ms(plan,28); if(r!=TTS_PARSE_OK)return r; }
        }
        if (uc>0 && uc<32 && uc!='\n'&&uc!='\r'&&uc!='\t') return TTS_PARSE_BAD_CHARACTER;
        if (isdigit(uc)) {
            const char *dw=digit_word((char)uc);
            tts_parse_result_t r=emit_word(plan,dw,strlen(dw));
            if(r!=TTS_PARSE_OK)return r;
            r=pause_ms(plan,35); if(r!=TTS_PARSE_OK)return r;
        } else if (uc==','||uc==';'||uc==':') {
            tts_parse_result_t r=pause_ms(plan,110); if(r!=TTS_PARSE_OK)return r;
        } else if (uc=='.'||uc=='?'||uc=='!') {
            plan->terminal=(uint8_t)uc;
            if (uc=='?') emphasize_last(plan,3,false);
            else if (uc=='!') emphasize_last(plan,2,true);
            else emphasize_last(plan,-2,false);
            tts_parse_result_t r=pause_ms(plan,uc=='.'?190:220); if(r!=TTS_PARSE_OK)return r;
        } else if (uc=='-'||uc=='/'||isspace(uc)||uc==0) {
            if (uc && plan->count && plan->units[plan->count-1].phone!=TTS_PAUSE) {
                tts_parse_result_t r=pause_ms(plan,28); if(r!=TTS_PARSE_OK)return r;
            }
        } else if (uc) {
            return TTS_PARSE_BAD_CHARACTER;
        }
    }
    while (plan->count && plan->units[plan->count-1].phone==TTS_PAUSE && plan->units[plan->count-1].duration_ms<=35)
        --plan->count;
    return plan->count ? TTS_PARSE_OK : TTS_PARSE_EMPTY;
}

static int phone_from_name(const char *s, size_t n) {
    for (int p=0;p<TTS_PHONE_COUNT;++p) {
        size_t pn=strlen(phone_names[p]);
        if (pn==n && strncmp(phone_names[p],s,n)==0) return p;
    }
    return -1;
}

tts_parse_result_t tts_plan_phonemes(tts_plan_t *plan, const char *symbols) {
    if (!plan || !symbols) return TTS_PARSE_BAD_ARGUMENT;
    tts_plan_clear(plan);
    size_t len=strnlen(symbols,TTS_MAX_TEXT+1u);
    if (!len) return TTS_PARSE_EMPTY;
    if (len>TTS_MAX_TEXT) return TTS_PARSE_TOO_LONG;
    plan->source_chars=(uint16_t)len;
    size_t i=0;
    while (i<len) {
        while (i<len && isspace((unsigned char)symbols[i])) ++i;
        if (i>=len) break;
        size_t start=i;
        while (i<len && !isspace((unsigned char)symbols[i])) ++i;
        size_t end=i;
        unsigned stress=0;
        if (end>start && symbols[end-1]>='0'&&symbols[end-1]<='2') {
            stress=(unsigned)(symbols[end-1]-'0'); --end;
        }
        if (end<=start || end-start>4) return TTS_PARSE_BAD_PHONEME;
        char up[5]={0};
        for(size_t k=0;k<end-start;++k) up[k]=(char)toupper((unsigned char)symbols[start+k]);
        int ph=phone_from_name(up,end-start);
        if (ph<0) return TTS_PARSE_BAD_PHONEME;
        tts_parse_result_t r=emit(plan,(tts_phone_t)ph,stress,stress?1:0);
        if (r!=TTS_PARSE_OK) return r;
    }
    return plan->count ? TTS_PARSE_OK : TTS_PARSE_EMPTY;
}
