// Headless GBA runner on libmgba (0.10.x).
// Usage: gbarun ROM SCRIPT   (see tools/headless/README.md for the script commands)
// Exits 1 if any expect fails or any waiting command times out.
#include <mgba/flags.h> // first: how libmgba was built decides struct mCore's layout
#include <mgba/core/core.h>
#include <mgba/core/config.h>
#include <mgba/core/log.h>
#include <mgba/core/serialize.h>
#include <mgba-util/vfs.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void nolog(struct mLogger *l, int c, enum mLogLevel lv, const char *f, va_list a) { (void)l;(void)c;(void)lv;(void)f;(void)a; }
static struct mLogger logger = { .log = nolog };
static struct mCore *core; static color_t *buf; static unsigned W, H; static long frame; static int failed;

static unsigned keymask(const char *s) {
    unsigned m = 0; char tmp[128]; strncpy(tmp, s, 127); tmp[127] = 0;
    for (char *t = strtok(tmp, "+"); t; t = strtok(NULL, "+")) {
        if (!strcmp(t,"A")) m|=1; else if (!strcmp(t,"B")) m|=2; else if (!strcmp(t,"SELECT")) m|=4;
        else if (!strcmp(t,"START")) m|=8; else if (!strcmp(t,"RIGHT")) m|=16; else if (!strcmp(t,"LEFT")) m|=32;
        else if (!strcmp(t,"UP")) m|=64; else if (!strcmp(t,"DOWN")) m|=128; else if (!strcmp(t,"R")) m|=256;
        else if (!strcmp(t,"L")) m|=512; else if (!strcmp(t,"NONE")) m|=0;
    }
    return m;
}
static void run(unsigned keys, int n) { core->setKeys(core, keys); for (int i = 0; i < n; i++) { core->runFrame(core); frame++; } }
static void shot(const char *f) {
    FILE *o = fopen(f, "wb"); fprintf(o, "P6\n%u %u\n255\n", W, H);
    for (unsigned i = 0; i < W*H; i++) { uint32_t c = buf[i]; unsigned char p[3] = { c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF }; fwrite(p, 1, 3, o); }
    fclose(o);
}

// --- Names -----------------------------------------------------------------
// Addresses and values can be numbers or names: NAME, NAME+OFF, NAME|1 (THUMB
// bit), and *NAME+OFF for "the pointer stored at NAME, plus OFF".
struct sym { char name[64]; uint32_t val; };
static struct sym *syms; static int numSyms, capSyms;

static void addsym(const char *name, uint32_t val) {
    if (numSyms == capSyms) syms = realloc(syms, (capSyms = capSyms ? capSyms * 2 : 4096) * sizeof *syms);
    snprintf(syms[numSyms].name, sizeof syms[0].name, "%s", name); syms[numSyms++].val = val;
}
static void loadsyms(const char *file) { // the output of arm-none-eabi-nm
    FILE *f = fopen(file, "r"); char line[512], name[256]; unsigned val;
    if (!f) { fprintf(stderr, "can't open %s\n", file); exit(1); }
    while (fgets(line, sizeof line, f)) if (sscanf(line, "%x %*c %255s", &val, name) == 2) addsym(name, val);
    fclose(f);
}
static uint32_t ev(const char *s) {
    int deref = *s == '*'; if (deref) s++;
    char name[256]; snprintf(name, sizeof name, "%s", s);
    uint32_t add = 0, or = 0, v; char *q;
    if ((q = strchr(name, '|'))) { or = strtoul(q + 1, 0, 0); *q = 0; }
    if ((q = strchr(name, '+'))) { add = strtoul(q + 1, 0, 0); *q = 0; }
    if (*name >= '0' && *name <= '9') v = strtoul(name, 0, 0);
    else {
        int i = numSyms - 1; // the last definition wins, so `def` overrides nm
        while (i >= 0 && strcmp(syms[i].name, name)) i--;
        if (i < 0) { fprintf(stderr, "unknown name %s\n", name); exit(1); }
        v = syms[i].val;
    }
    if (deref) v = core->busRead32(core, v);
    return (v + add) | or;
}
struct funcs { uint32_t f[4]; int n; };
static struct funcs findfuncs(const char *name) { // every function of that name (two files can define one)
    struct funcs r = {{0}, 0};
    for (int i = 0; i < numSyms && r.n < 4; i++) if (!strcmp(syms[i].name, name)) r.f[r.n++] = syms[i].val | 1;
    if (!r.n) { fprintf(stderr, "unknown name %s\n", name); exit(1); }
    return r;
}
static int isfunc(const struct funcs *r, uint32_t f) { for (int i = 0; i < r->n; i++) if (r->f[i] == f) return 1; return 0; }

// The 128 KB flash chip: FILE's contents, or erased. Always a copy, so FILE is never written.
static int insertsave(const char *file) {
    static uint8_t flash[0x20000]; memset(flash, 0xFF, sizeof flash);
    if (file) { FILE *f = fopen(file, "rb"); if (!f) return 0; size_t n = fread(flash, 1, sizeof flash, f); fclose(f); if (n < sizeof flash) return 0; }
    return core->loadSave(core, VFileMemChunk(flash, sizeof flash));
}

// --- Traces ----------------------------------------------------------------
static struct { uint32_t addr; FILE *f; } traces[16]; static int numTraces;

static unsigned alsoHeld; // the `keys` command: held on top of whatever a command presses
static void step(unsigned keys) { // one frame, then the traces
    run(keys | alsoHeld, 1);
    for (int i = 0; i < numTraces; i++) fprintf(traces[i].f, "%08x\n", core->busRead32(core, traces[i].addr));
}
static void steps(unsigned keys, int n) { while (n-- > 0) step(keys); }
static void timeout(const char *cmd, const char *what) { printf("[%ld] %s %s TIMEOUT\n", frame, cmd, what); failed = 1; }

static int taskactive(uint32_t func) { // gTasks: 16 entries of 40 bytes, function first, isActive at 4
    uint32_t t = ev("gTasks"); for (int i = 0; i < 16; i++) if (core->busRead32(core, t + 40 * i) == (func | 1) && core->busRead8(core, t + 40 * i + 4)) return 1;
    return 0;
}

static int walk(unsigned key, int tiles, int max) { // waits for anyone who stands in the way
    uint32_t to = core->busRead32(core, ev("*gSaveBlock1Ptr")); int16_t x = to, y = to >> 16;
    x += (key == 16 ? tiles : key == 32 ? -tiles : 0); y += (key == 128 ? tiles : key == 64 ? -tiles : 0);
    to = (uint16_t)x | (uint32_t)(uint16_t)y << 16;
    for (int i = 0; i < max; i++) { if (core->busRead32(core, ev("*gSaveBlock1Ptr")) == to) { steps(0, 24); return 1; } step(i % 24 < 4 ? key : 0); }
    return 0;
}

// --- autobattle ------------------------------------------------------------
// Plays a battle with fixed choices until gMain.inBattle clears. Each press
// depends only on which menu is up and how long it has been up, never on the
// frame count, so the choices are the same at every battle speed:
//   action and target menus: A (FIGHT, the default target)
//   move menu: the 1st, 2nd, 3rd... move in turn, then A
//   party menu (a Pokemon fainted): the next Pokemon down that can be sent
//   no menu: A now and then, for text that waits for a button
// With a file, writes hashes of the palette and of video memory at every menu, and of the
// message window after every message that doesn't wait for a button.
static void drawframes(int on) { // mGBA draws 1 frame in 10 when off; the game's own timing doesn't change
    mCoreConfigSetIntValue(&core->config, "frameskip", on ? 0 : 9); core->reloadConfigOption(core, "frameskip", NULL);
}
static uint32_t hashmem(uint32_t addr, uint32_t size) { // FNV-1a
    uint32_t h = 0x811C9DC5; for (uint32_t i = 0; i < size; i += 4) h = (h ^ core->busRead32(core, addr + i)) * 0x01000193; return h;
}
// All of video memory, with the 7 tilemap cells of the "HOLD R" prompt read as plain border. They
// are on BG0's message page, which is off screen at a menu, and are reset only once the frame the
// menu opened in is over: in a multi battle the AI can make that frame 20 video frames long.
static uint32_t hashvram(void) {
    uint32_t h = 0x811C9DC5;
    for (uint32_t a = 0x06000000; a < 0x06018000; a += 4) {
        uint32_t w = core->busRead32(core, a);
        for (int half = 0; half < 2; half++)
            if (a + 2 * half >= 0x0600C4EA && a + 2 * half <= 0x0600C4F6) w = (w & ~(0xFFFFu << 16 * half)) | 0x0Fu << 16 * half;
        h = (h ^ w) * 0x01000193;
    }
    return h;
}
static int autobattle(int max, FILE *menus) {
    static const struct { unsigned key; int down, up; } party[] = {{128,4,26},{1,4,26},{1,4,90},{2,4,26},{2,4,56}};
    uint32_t inBattle = ev("gMain+0x439"), cb2 = ev("gMain+4"), battle = ev("BattleMainCB2|1"), menu = ev("CB2_UpdatePartyMenu|1");
    uint32_t funcs = ev("gBattlerControllerFuncs"), mons = ev("gBattleMons"), cursor = ev("gMoveSelectionCursor");
    struct funcs action = findfuncs("HandleInputChooseAction"), move = findfuncs("HandleInputChooseMove"), target = findfuncs("HandleInputChooseTarget");
    uint32_t last = 0; int lastBattler = -1, up = 0, partyTime = 0, idle = 0, moveMenus[4] = {0};
    uint32_t printer = ev("sTextPrinters"), printing = printer + 0x1B, lastText = 0; int wasPrinting = 0, printed = 0, waited = 0; // the message window's printer
    for (int n = 0; n < max; n++) {
        if (!(core->busRead8(core, inBattle) & 2)) return 1;
        int now = core->busRead8(core, printing); uint32_t text = core->busRead32(core, printer);
        if (printed && !--printed && menus) fprintf(menus, "message %08x\n", hashmem(0x06001200, 26 * 4 * 32));
        if (text < lastText) waited = 0; // a new message: they are all expanded into one buffer
        if (now && core->busRead8(core, printing + 1) != 0) waited = 1; // for a button: an arrow bounces, and what follows depends on the press
        // Text in ROM is the empty string that clears the window; whether it is ever seen printing is chance
        if (wasPrinting && !now && !waited && text < 0x08000000) printed = 2; // two frames later it is in video memory, and still there
        wasPrinting = now; lastText = text;
        uint32_t c = core->busRead32(core, cb2), func = 0; unsigned key = 0; int battler = -1;
        if (c == battle) {
            for (int i = 0; i < 4; i++) {
                uint32_t f = core->busRead32(core, funcs + 4 * i);
                if (isfunc(&action, f) || isfunc(&move, f) || isfunc(&target, f)) { func = f; battler = i; }
            }
            if (func != last || battler != lastBattler) { up = 0; idle = 0; last = func; lastBattler = battler; }
            if (func) {
                up++;
                if (up == 20 && menus) fprintf(menus, "%s palette %08x vram %08x\n", isfunc(&action, func) ? "action" : isfunc(&move, func) ? "move" : "target", hashmem(0x05000000, 0x400), hashvram());
                if (up == 20 && isfunc(&move, func)) {
                    int moves = 0;
                    for (int i = 0; i < 4; i++) if (core->busRead16(core, mons + 88 * battler + 12 + 2 * i)) moves++;
                    core->rawWrite8(core, cursor + battler, -1, moves ? moveMenus[battler] % moves : 0); moveMenus[battler]++;
                }
                if (up >= 24 && up < 40) key = 1; // long: the game reads no keys for 4 or 5 frames while the AI picks a move
                if (up > 90) up = 20; // not taken (the game missed A's release while it was busy): press again
            } else if (++idle % 48 < 4) key = 1;
            partyTime = 0;
        } else if (c == menu) {
            int t = partyTime++ - 60;
            if (t >= 0) {
                int total = 0, i = 0; for (int j = 0; j < 5; j++) total += party[j].down + party[j].up;
                for (t %= total; t >= party[i].down + party[i].up; i++) t -= party[i].down + party[i].up;
                if (t < party[i].down) key = party[i].key;
            }
            last = 0; idle = 0;
        } else idle = 0;
        step(key);
    }
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: gbarun ROM SCRIPT\n"); return 1; }
    mLogSetDefaultLogger(&logger);
    core = mCoreFind(argv[1]); if (!core || !core->init(core)) { fprintf(stderr, "core init failed\n"); return 1; }
    mCoreInitConfig(core, NULL);
    core->desiredVideoDimensions(core, &W, &H);
    buf = calloc(W * H, sizeof(color_t)); core->setVideoBuffer(core, buf, W);
    if (!mCoreLoadFile(core, argv[1])) { fprintf(stderr, "load failed\n"); return 1; }
    FILE *s = fopen(argv[2], "r"); char line[1024]; int reset = 0;
    insertsave(NULL);
    if (!s) { fprintf(stderr, "can't open %s\n", argv[2]); return 1; }
    while (fgets(line, sizeof line, s)) {
        char *h = strchr(line, '#'); if (h) *h = 0;
        char cmd[64] = {0}, a[256] = {0}, b[256] = {0}, c[256] = {0}, d[64] = {0};
        int n = sscanf(line, "%63s %255s %255s %255s %63s", cmd, a, b, c, d);
        if (n < 1) continue;
        if (!strcmp(cmd, "save")) { if (!insertsave(a)) { fprintf(stderr, "can't load save %s\n", a); return 1; } continue; }
        if (!strcmp(cmd, "symbols")) { loadsyms(a); continue; }
        if (!strcmp(cmd, "def")) { addsym(a, ev(b)); continue; }
        if (!reset) { core->reset(core); reset = 1; }
        if (!strcmp(cmd, "wait")) steps(0, atoi(a));
        else if (!strcmp(cmd, "hold")) steps(keymask(a), atoi(b));
        else if (!strcmp(cmd, "tap")) { steps(keymask(a), 4); steps(0, 8); }
        else if (!strcmp(cmd, "taps")) { for (int i = 0; i < atoi(b); i++) { steps(keymask(a), 4); steps(0, 8); } }
        else if (!strcmp(cmd, "keys")) alsoHeld = *a ? keymask(a) : 0;
        else if (!strcmp(cmd, "shot")) { shot(a); printf("[%ld] shot %s\n", frame, a); }
        else if (!strcmp(cmd, "mark")) printf("[%ld] mark %s\n", frame, a);
        else if (!strcmp(cmd, "state_save")) { struct VFile *vf = VFileOpen(a, O_CREAT|O_TRUNC|O_RDWR); mCoreSaveStateNamed(core, vf, SAVESTATE_SAVEDATA|SAVESTATE_RTC); vf->close(vf); printf("[%ld] state_save %s\n", frame, a); }
        else if (!strcmp(cmd, "state_load")) { struct VFile *vf = VFileOpen(a, O_RDONLY); int ok = vf && mCoreLoadStateNamed(core, vf, SAVESTATE_SAVEDATA|SAVESTATE_RTC); if (vf) vf->close(vf); printf("[%ld] state_load %s %s\n", frame, a, ok ? "ok" : "FAIL"); if (!ok) failed = 1; }
        else if (!strcmp(cmd, "peek8")) printf("[%ld] peek8 %s = 0x%02x\n", frame, a, core->busRead8(core, ev(a)));
        else if (!strcmp(cmd, "peek16")) printf("[%ld] peek16 %s = 0x%04x\n", frame, a, core->busRead16(core, ev(a)));
        else if (!strcmp(cmd, "peek32")) printf("[%ld] peek32 %s = 0x%08x\n", frame, a, core->busRead32(core, ev(a)));
        else if (!strcmp(cmd, "poke8")) core->rawWrite8(core, ev(a), -1, ev(b));
        else if (!strcmp(cmd, "poke16")) core->rawWrite16(core, ev(a), -1, ev(b));
        else if (!strcmp(cmd, "poke32")) core->rawWrite32(core, ev(a), -1, ev(b));
        else if (!strcmp(cmd, "setbits8")) { uint32_t ad = ev(a), m = ev(b); core->rawWrite8(core, ad, -1, (core->busRead8(core, ad) & ~m) | ev(c)); }
        else if (!strcmp(cmd, "load")) { FILE *i = fopen(a, "rb"); uint32_t ad = ev(b); int ch; if (!i) { fprintf(stderr, "can't open %s\n", a); return 1; } while ((ch = fgetc(i)) != EOF) core->rawWrite8(core, ad++, -1, ch); fclose(i); }
        else if (!strcmp(cmd, "dump")) { uint32_t ad = ev(a); int len = ev(b); FILE *o = fopen(c, "wb"); for (int i = 0; i < len; i++) fputc(core->busRead8(core, ad+i), o); fclose(o); }
        else if (!strcmp(cmd, "trace32")) { if (numTraces == 16) { fprintf(stderr, "too many traces\n"); return 1; } traces[numTraces].addr = ev(a); traces[numTraces++].f = fopen(b, "w"); }
        else if (!strcmp(cmd, "trace_off")) { while (numTraces) fclose(traces[--numTraces].f); }
        else if (!strcmp(cmd, "waitfor32")) { uint32_t ad = ev(a), v = ev(b); int mx = atoi(c), i = 0; while (core->busRead32(core, *a == '*' ? ev(a) : ad) != v && i < mx) { step(0); i++; } if (i < mx) printf("[%ld] waitfor32 %s hit\n", frame, a); else timeout(cmd, a); }
        else if (!strcmp(cmd, "tapuntil32")) { uint32_t ad = ev(a), v = ev(b); unsigned k = keymask(c); int mx = atoi(d), i = 0; while (core->busRead32(core, *a == '*' ? ev(a) : ad) != v && i < mx) { step(i % 24 < 4 ? k : 0); i++; } if (i < mx) printf("[%ld] tapuntil32 %s hit\n", frame, a); else timeout(cmd, a); }
        else if (!strcmp(cmd, "tapuntiltask")) { uint32_t v = ev(a); unsigned k = keymask(b); int mx = atoi(c), i = 0; while (!taskactive(v) && i < mx) { step(i % 24 < 4 ? k : 0); i++; } if (i < mx) printf("[%ld] tapuntiltask %s hit\n", frame, a); else timeout(cmd, a); }
        else if (!strcmp(cmd, "walk")) { if (!walk(keymask(a), atoi(b), 3000)) timeout(cmd, a); }
        else if (!strcmp(cmd, "autobattle")) { FILE *m = *b ? fopen(b, "w") : NULL; drawframes(0); int ok = autobattle(atoi(a), m); drawframes(1); if (m) fclose(m); if (ok) printf("[%ld] autobattle done\n", frame); else timeout(cmd, a); }
        else if (!strcmp(cmd, "orbyte_ptr")) { uint32_t p = core->busRead32(core, ev(a)) + ev(b); core->rawWrite8(core, p, -1, core->busRead8(core, p) | ev(c)); }
        else if (!strcmp(cmd, "expect32")) { uint32_t got = core->busRead32(core, ev(a)), want = ev(b); printf("[%ld] expect32 %s = 0x%08x (want 0x%08x) %s\n", frame, a, got, want, got == want ? "OK" : "FAIL"); if (got != want) failed = 1; }
        else if (!strcmp(cmd, "expect8")) { uint32_t got = core->busRead8(core, ev(a)) & ev(b), want = ev(c); printf("[%ld] expect8 %s & %s = 0x%02x (want 0x%02x) %s\n", frame, a, b, got, want, got == want ? "OK" : "FAIL"); if (got != want) failed = 1; }
        else if (!strcmp(cmd, "sav_out")) { void *data; size_t sz = core->savedataClone(core, &data); FILE *o = fopen(a, "wb"); fwrite(data, 1, sz, o); fclose(o); free(data); }
        else { fprintf(stderr, "unknown cmd %s\n", cmd); failed = 1; }
        fflush(stdout);
    }
    core->deinit(core); return failed;
}
