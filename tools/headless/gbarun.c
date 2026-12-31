// Headless GBA runner on libmgba (0.10.x). See tools/headless/README.md for the commands.
// Usage: gbarun ROM SCRIPT
//          Runs a script. Exits 1 if any expect fails or any waiting command times out.
//        gbarun ROM -i [--symbols NM.txt] [--map LINK.map] [--save FILE] [--rtc MS] [--stub FILE]
//          Reads one command per line from stdin and answers each with exactly one line.
#include <mgba/flags.h> // first: how libmgba was built decides struct mCore's layout
#include <mgba/core/core.h>
#include <mgba/core/config.h>
#include <mgba/core/log.h>
#include <mgba/core/serialize.h>
#include <mgba/core/version.h>
#include <mgba/internal/arm/arm.h>
#include <mgba-util/vfs.h>
#include <setjmp.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef __linux__
#include <signal.h>
#include <sys/prctl.h>
#endif

static struct mCore *core; static color_t *buf; static unsigned W, H; static long frame; static int failed;

// The game's own debug output (DebugPrintf), kept until the `logs` command asks for it
static char logText[65536]; static size_t logLen; static int logLines;
static void keeplog(struct mLogger *l, int cat, enum mLogLevel lv, const char *f, va_list a) {
    (void)l; (void)lv; char line[1024]; const char *id = mLogCategoryId(cat);
    if (!id || strcmp(id, "gba.debug")) return;
    int n = vsnprintf(line, sizeof line, f, a); if (n > (int)sizeof line - 1) n = sizeof line - 1;
    if (n < 0 || logLen + 2 * n + 3 > sizeof logText) return;
    for (int i = 0; i < n; i++) { if (line[i] == '\n' || line[i] == '\r' || line[i] == '\\') { logText[logLen++] = '\\'; logText[logLen++] = line[i] == '\\' ? '\\' : 'n'; } else logText[logLen++] = line[i]; }
    logText[logLen++] = '\\'; logText[logLen++] = 'n'; logText[logLen] = 0; logLines++;
}
static struct mLogger logger = { .log = keeplog };

// --- Errors -----------------------------------------------------------------
// A command that can't be carried out changes nothing. Interactive mode answers "ERR ..." and
// goes on; script mode prints the reason and stops, as it always has.
static jmp_buf onError; static char errorText[512]; static int interactive;
static void fail(const char *f, ...) {
    va_list a; va_start(a, f); vsnprintf(errorText, sizeof errorText, f, a); va_end(a);
    if (interactive) longjmp(onError, 1);
    fprintf(stderr, "%s\n", errorText); exit(1);
}
static FILE *openfile(const char *name, const char *mode) { FILE *f = fopen(name, mode); if (!f) fail("can't open %s", name); return f; }

static void closefile(FILE *f, const char *name) { int bad = ferror(f); if (fclose(f) || bad) fail("can't write %s", name); } // a full disk shows here at the latest

static unsigned keymask(const char *s) {
    unsigned m = 0; char tmp[128]; strncpy(tmp, s, 127); tmp[127] = 0;
    char *rest; for (char *t = strtok_r(tmp, "+", &rest); t; t = strtok_r(NULL, "+", &rest)) {
        if (!strcmp(t,"A")) m|=1; else if (!strcmp(t,"B")) m|=2; else if (!strcmp(t,"SELECT")) m|=4;
        else if (!strcmp(t,"START")) m|=8; else if (!strcmp(t,"RIGHT")) m|=16; else if (!strcmp(t,"LEFT")) m|=32;
        else if (!strcmp(t,"UP")) m|=64; else if (!strcmp(t,"DOWN")) m|=128; else if (!strcmp(t,"R")) m|=256;
        else if (!strcmp(t,"L")) m|=512; else if (!strcmp(t,"NONE")) m|=0;
        else if (interactive) fail("unknown key %s", t);
    }
    return m;
}
static void run(unsigned keys, int n) { core->setKeys(core, keys); for (int i = 0; i < n; i++) { core->runFrame(core); frame++; } }
static void shot(const char *f) {
    FILE *o = openfile(f, "wb"); fprintf(o, "P6\n%u %u\n255\n", W, H);
    for (unsigned i = 0; i < W*H; i++) { uint32_t c = buf[i]; unsigned char p[3] = { c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF }; fwrite(p, 1, 3, o); }
    closefile(o, f);
}

// --- Names -----------------------------------------------------------------
// Addresses and values can be numbers or names: NAME, NAME+OFF, NAME|1 (THUMB
// bit), *NAME+OFF for "the pointer stored at NAME, plus OFF", and NAME@file.o
// for the one that file.o defines (needs --map).
struct sym { char *name; uint32_t val, size; int isDef, next; };
static struct sym *syms; static int numSyms, capSyms, heads[65536];
struct range { char *obj; uint32_t start, end; };
static struct range *ranges; static int numRanges, capRanges;

static unsigned hashname(const char *s) { unsigned h = 5381; while (*s) h = h * 33 ^ (unsigned char)*s++; return h & 0xFFFF; }
static void addsym(const char *name, uint32_t val, uint32_t size, int isDef) {
    if (numSyms == capSyms) syms = realloc(syms, (capSyms = capSyms ? capSyms * 2 : 65536) * sizeof *syms);
    unsigned h = hashname(name);
    syms[numSyms] = (struct sym){ strdup(name), val, size, isDef, heads[h] }; heads[h] = ++numSyms; // newest first
}
static void loadsyms(const char *file) { // the output of arm-none-eabi-nm, with or without -S
    FILE *f = openfile(file, "r"); char line[1024], a[512], b[512], c[512]; unsigned val;
    while (fgets(line, sizeof line, f)) {
        int n = sscanf(line, "%x %511s %511s %511s", &val, a, b, c);
        if (n == 3 && *b != '$') addsym(b, val, 0, 0);
        else if (n == 4 && *c != '$') addsym(c, val, strtoul(a, 0, 16), 0);
    }
    fclose(f);
}
static void loadmap(const char *file) { // where each object file's sections went, from the link map
    FILE *f = openfile(file, "r"); char line[2048], path[1024]; unsigned start, size;
    while (fgets(line, sizeof line, f)) {
        // " .text  0x08001234  0x56 src/main.o"; a long section name puts the rest on its own line
        if (sscanf(line, " %*s 0x%x 0x%x %1023s", &start, &size, path) != 3 && sscanf(line, " 0x%x 0x%x %1023s", &start, &size, path) != 3) continue;
        size_t n = strlen(path); if (n < 3 || strcmp(path + n - 2, ".o") || !size || start < 0x02000000) continue;
        char *base = strrchr(path, '/'); base = base ? base + 1 : path;
        if (numRanges == capRanges) ranges = realloc(ranges, (capRanges = capRanges ? capRanges * 2 : 4096) * sizeof *ranges);
        ranges[numRanges++] = (struct range){ strdup(base), start, start + size };
    }
    fclose(f);
}
static int inobject(uint32_t v, const char *obj) {
    for (int i = 0; i < numRanges; i++) if (v >= ranges[i].start && v < ranges[i].end && !strcmp(ranges[i].obj, obj)) return 1;
    return 0;
}
static struct sym *findsym(char *name) { // cuts off name's @object
    struct sym *found = NULL; char *obj = strchr(name, '@'); if (obj) *obj++ = 0;
    for (int i = heads[hashname(name)]; i; i = syms[i - 1].next) {
        struct sym *s = &syms[i - 1];
        if (strcmp(s->name, name) || (obj && !inobject(s->val, obj))) continue;
        if (!found) found = s; // the last definition wins, so `def` overrides nm
        if (found->isDef || !(interactive || obj)) break;
        if (s->val != found->val) fail("%s is defined more than once%s", name, obj ? " in that object" : ": add @file.o");
    }
    if (!found) fail("unknown name %s%s%s", name, obj ? "@" : "", obj ? obj : "");
    return found;
}
// An expression, looked up once and evaluated as often as needed: a pointer can move
struct expr { uint32_t base, add, or; int deref; };
static struct expr parse(const char *s) {
    struct expr e = {0}; char name[256], *q; e.deref = *s == '*'; snprintf(name, sizeof name, "%s", s + e.deref);
    if (!*name) fail("missing address or value");
    if ((q = strchr(name, '|'))) { e.or = strtoul(q + 1, 0, 0); *q = 0; }
    while ((q = strrchr(name, '+'))) { e.add += strtoul(q + 1, 0, 0); *q = 0; }
    if (*name >= '0' && *name <= '9') { e.base = strtoul(name, &q, 0); if (*q && interactive) fail("bad number %s", name); }
    else e.base = findsym(name)->val;
    return e;
}
static uint32_t eval(const struct expr *e) { return ((e->deref ? core->busRead32(core, e->base) : e->base) + e->add) | e->or; }
static uint32_t ev(const char *s) { struct expr e = parse(s); return eval(&e); }
struct funcs { uint32_t f[8]; int n; };
static struct funcs findfuncs(const char *name) { // every function of that name (two files can define one)
    struct funcs r = {{0}, 0};
    for (int i = heads[hashname(name)]; i; i = syms[i - 1].next) if (!strcmp(syms[i - 1].name, name) && r.n < 8) r.f[r.n++] = syms[i - 1].val | 1;
    if (!r.n) fail("unknown name %s", name);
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

static int findtask(uint32_t table, uint32_t func) { // gTasks: 16 entries of 40 bytes, function first, isActive at 4
    for (int i = 0; i < 16; i++) if (core->busRead32(core, table + 40 * i) == (func | 1) && core->busRead8(core, table + 40 * i + 4)) return i;
    return -1;
}
static int taskactive(uint32_t func) { return findtask(ev("gTasks"), func) >= 0; }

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
// info: open and close the L+R screen at every action menu, before choosing.
// keysOn: held throughout, or with a period, held and let go in turn for that many frames.
static int autobattle(int max, FILE *menus, int info, unsigned keysOn, int period) {
    static const struct { unsigned key; int down, up; } party[] = {{128,4,26},{1,4,26},{1,4,90},{2,4,26},{2,4,56}};
    uint32_t inBattle = ev("gMain+0x439"), cb2 = ev("gMain+4"), battle = ev("BattleMainCB2|1"), menu = ev("CB2_UpdatePartyMenu|1");
    uint32_t funcs = ev("gBattlerControllerFuncs"), mons = ev("gBattleMons"), cursor = ev("gMoveSelectionCursor");
    struct funcs action = findfuncs("HandleInputChooseAction"), move = findfuncs("HandleInputChooseMove"), target = findfuncs("HandleInputChooseTarget");
    uint32_t last = 0; int lastBattler = -1, up = 0, partyTime = 0, idle = 0, moveMenus[4] = {0};
    uint32_t printer = ev("sTextPrinters"), printing = printer + 0x1B, lastText = 0; int wasPrinting = 0, printed = 0, waited = 0; // the message window's printer
    uint32_t infoScreen = info ? ev("CB2_BattleInfo|1") : 0; int looked = 0; unsigned held = alsoHeld;
    for (int n = 0; n < max; n++) {
        if (!(core->busRead8(core, inBattle) & 2)) { alsoHeld = held; return 1; }
        if (keysOn) alsoHeld = held | (!period || n / period % 2 == 0 ? keysOn : 0);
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
            if (func != last || battler != lastBattler) { up = 0; idle = 0; last = func; lastBattler = battler; looked = 0; }
            if (func) {
                up++;
                if (up == 20 && menus) fprintf(menus, "%s palette %08x vram %08x\n", isfunc(&action, func) ? "action" : isfunc(&move, func) ? "move" : "target", hashmem(0x05000000, 0x400), hashvram());
                if (up == 20 && isfunc(&move, func)) {
                    int moves = 0;
                    for (int i = 0; i < 4; i++) if (core->busRead16(core, mons + 88 * battler + 12 + 2 * i)) moves++;
                    core->rawWrite8(core, cursor + battler, -1, moves ? moveMenus[battler] % moves : 0); moveMenus[battler]++;
                }
                if (info && up == 24 && !looked && isfunc(&action, func)) { // L+R, a while on the screen, B
                    looked = 1; int t;
                    for (t = 0; t < 300 && core->busRead32(core, cb2) != infoScreen; t++) step(t % 24 < 4 ? 0x300 : 0);
                    steps(0, 60);
                    for (; t < 600 && core->busRead32(core, cb2) != battle; t++) step(t % 24 < 4 ? 2 : 0);
                    for (; t < 900 && !isfunc(&action, core->busRead32(core, funcs + 4 * battler)); t++) step(0);
                    if (t == 900) { alsoHeld = held; return 0; }
                    wasPrinting = printed = 0; steps(0, 10); continue;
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
    alsoHeld = held; return 0;
}

// --- The cartridge clock ----------------------------------------------------
static long long rtcMs; static int rtcSet;
static void applyrtc(void) { if (rtcSet) { core->rtc.override = RTC_FIXED; core->rtc.value = rtcMs; } } // a loaded state brings its own
static void setrtc(const char *ms) { rtcMs = strtoll(ms, 0, 0); rtcSet = 1; applyrtc(); }

static void md5file(const char *name, char *out) { // RFC 1321
    static const uint8_t rot[16] = {7,12,17,22,5,9,14,20,4,11,16,23,6,10,15,21}; static uint32_t K[64];
    static const uint32_t half[] = { // floor(2^32 * |sin(i + 1)|)
        0xd76aa478,0xe8c7b756,0x242070db,0xc1bdceee,0xf57c0faf,0x4787c62a,0xa8304613,0xfd469501,0x698098d8,0x8b44f7af,0xffff5bb1,0x895cd7be,0x6b901122,0xfd987193,0xa679438e,0x49b40821,
        0xf61e2562,0xc040b340,0x265e5a51,0xe9b6c7aa,0xd62f105d,0x02441453,0xd8a1e681,0xe7d3fbc8,0x21e1cde6,0xc33707d6,0xf4d50d87,0x455a14ed,0xa9e3e905,0xfcefa3f8,0x676f02d9,0x8d2a4c8a,
        0xfffa3942,0x8771f681,0x6d9d6122,0xfde5380c,0xa4beea44,0x4bdecfa9,0xf6bb4b60,0xbebfbc70,0x289b7ec6,0xeaa127fa,0xd4ef3085,0x04881d05,0xd9d4d039,0xe6db99e5,0x1fa27cf8,0xc4ac5665,
        0xf4292244,0x432aff97,0xab9423a7,0xfc93a039,0x655b59c3,0x8f0ccc92,0xffeff47d,0x85845dd1,0x6fa87e4f,0xfe2ce6e0,0xa3014314,0x4e0811a1,0xf7537e82,0xbd3af235,0x2ad7d2bb,0xeb86d391};
    memcpy(K, half, sizeof K);
    FILE *f = openfile(name, "rb"); fseek(f, 0, SEEK_END); size_t n = ftell(f), total = (n + 8) / 64 * 64 + 64; rewind(f);
    uint8_t *d = calloc(total, 1); if (fread(d, 1, n, f) != n) fail("can't read %s", name);
    fclose(f); d[n] = 0x80; uint64_t bits = (uint64_t)n * 8; memcpy(d + total - 8, &bits, 8);
    uint32_t h[4] = {0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476};
    for (size_t at = 0; at < total; at += 64) {
        uint32_t w[16], a = h[0], b = h[1], c = h[2], e = h[3]; memcpy(w, d + at, 64);
        for (int i = 0; i < 64; i++) {
            uint32_t g, t; int k;
            if (i < 16) { g = (b & c) | (~b & e); k = i; } else if (i < 32) { g = (e & b) | (~e & c); k = (5 * i + 1) & 15; }
            else if (i < 48) { g = b ^ c ^ e; k = (3 * i + 5) & 15; } else { g = c ^ (b | ~e); k = (7 * i) & 15; }
            t = e; e = c; c = b; g += a + K[i] + w[k]; a = t; int r = rot[i / 16 * 4 + i % 4]; b += g << r | g >> (32 - r);
        }
        h[0] += a; h[1] += b; h[2] += c; h[3] += e;
    }
    free(d); for (int i = 0; i < 16; i++) sprintf(out + 2 * i, "%02x", h[i / 4] >> 8 * (i % 4) & 0xFF);
}

// --- Commands shared by script and interactive mode -------------------------
static char reply[40960]; static int replyLen; static char *args[4200]; static int numArgs;
static const char *say(const char *f, ...) { va_list a; va_start(a, f); replyLen = vsnprintf(reply, sizeof reply, f, a); va_end(a); return reply; }
static void add(const char *f, ...) { va_list a; va_start(a, f); replyLen += vsnprintf(reply + replyLen, sizeof reply - replyLen, f, a); va_end(a); }
static const char *arg(int i) { if (i >= numArgs) fail("%s: missing argument %d", args[0], i); return args[i]; }
static long num(int i) { char *end; long v = strtol(arg(i), &end, 0); if (*end) fail("%s: %s is not a number", args[0], args[i]); return v; }
static unsigned keysarg(int i) { return i < numArgs ? keymask(args[i]) : 0; }

static uint32_t readn(uint32_t a, int size) { // unaligned too: the GBA would rotate or mask
    uint32_t v = 0; for (int i = 0; i < size; i++) v |= (uint32_t)core->busRead8(core, a + i) << 8 * i; return v;
}
static void split(char *line) { numArgs = 0; for (char *t = strtok(line, " \t\r\n"); t && numArgs < 4200; t = strtok(NULL, " \t\r\n")) args[numArgs++] = t; }
static struct { const char *file; int info, period; unsigned held; } battleArgs;
static void readbattleargs(void) { // MAX [FILE] [info] [keys=KEYS[/N]]
    memset(&battleArgs, 0, sizeof battleArgs);
    for (int i = 2; i < numArgs; i++) {
        char *slash;
        if (!strcmp(args[i], "info")) battleArgs.info = 1;
        else if (!strncmp(args[i], "keys=", 5)) { if ((slash = strchr(args[i], '/'))) { *slash = 0; battleArgs.period = atoi(slash + 1); } battleArgs.held = keymask(args[i] + 5); }
        else battleArgs.file = args[i];
    }
}

// Waits. A condition is tested before every frame; with KEYS, they are tapped 4 frames in every 24,
// never in a frame where the condition already holds.
struct cond { int kind, size, negate, idx; struct expr addr; uint32_t mask, val, table; };
enum { MEMORY, TASK, TASK_GONE, TASK_DATA };
static int holds(const struct cond *c) {
    if (c->kind == MEMORY) return ((readn(eval(&c->addr), c->size) & c->mask) == c->val) != c->negate;
    int t = findtask(c->table, c->val);
    if (c->kind == TASK_GONE) return t < 0;
    if (c->kind == TASK) return t >= 0;
    for (t = 0; t < 16; t++) { // more than one task can run the function
        uint32_t a = c->table + 40 * t;
        if (core->busRead32(core, a) == (c->val | 1) && core->busRead8(core, a + 4) && (int16_t)core->busRead16(core, a + 8 + 2 * c->idx) == (int16_t)c->mask) return 1;
    }
    return 0;
}
static const char *waitcond(const struct cond *c, int max, unsigned keys, const char *what) {
    int n = 0;
    while (!holds(c)) { if (n >= max) return say("TIMEOUT frames=%d %s", n, what); step(n % 24 < 4 ? keys : 0); n++; }
    say("OK frames=%d", n);
    if (c->kind == TASK) add(" id=%d", findtask(c->table, c->val));
    return reply;
}

static uint32_t ewramEnd(void) { // from the table PokeDaisy reads (src/pokedaisy_table.c); 0 if the ROM has none
    static uint32_t end; static int known; if (known) return end;
    known = 1;
    size_t size; const uint8_t *rom = core->getMemoryBlock(core, 8, &size); if (!rom) return 0;
    for (size_t i = 0; i + 36 < size; i += 4) if (!memcmp(rom + i, "PKDAISY", 8)) {
        int count = rom[i + 34] | rom[i + 35] << 8;
        for (int k = 0; k < count && i + 36 + 36 * k + 36 <= size; k++) { const uint8_t *e = rom + i + 36 + 36 * k; if (!strncmp((const char *)e, "meta.ewramEnd", 32)) memcpy(&end, e + 32, 4); }
        break;
    }
    return end;
}

// `call`: runs a game function from inside the main loop, through a stub (tools/regress/stub/call.s)
// written to EWRAM the game doesn't use. gMain.callback1 points at the stub for one step.
#define STUB 0x0203F800
#define BLOCK (STUB + 0x80) // function, 6 arguments, result, done, old callback1, &callback1
static uint8_t stub[0x80]; static size_t stubLen; static int callPending;
static void loadstub(const char *file) { FILE *f = openfile(file, "rb"); stubLen = fread(stub, 1, sizeof stub, f); fclose(f); }
static const char *callfunc(void) {
    uint32_t func = ev(arg(1)) | 1; long max = num(2); uint32_t a[6] = {0}, end = ewramEnd();
    if (numArgs > 9) fail("call: at most 6 arguments");
    for (int i = 3; i < numArgs; i++) a[i - 3] = ev(args[i]);
    if (!stubLen) fail("nostub");
    if (!end) fail("notable");
    if (end > STUB) fail("EWRAM is in use up to 0x%08x", end);
    if (callPending) fail("busy");
    uint32_t cb1 = ev("gMain"), old = core->busRead32(core, cb1); uint8_t under[0xC0];
    for (int i = 0; i < 0xC0; i++) under[i] = core->busRead8(core, STUB + i);
    for (size_t i = 0; i < stubLen; i++) core->rawWrite8(core, STUB + i, -1, stub[i]);
    core->rawWrite32(core, BLOCK, -1, func);
    for (int i = 0; i < 6; i++) core->rawWrite32(core, BLOCK + 4 + 4 * i, -1, a[i]);
    core->rawWrite32(core, BLOCK + 0x1C, -1, 0); core->rawWrite32(core, BLOCK + 0x20, -1, 0);
    core->rawWrite32(core, BLOCK + 0x24, -1, old); core->rawWrite32(core, BLOCK + 0x28, -1, cb1);
    core->rawWrite32(core, cb1, -1, STUB | 1);
    int n = 0; while (core->busRead32(core, BLOCK + 0x20) != 2 && n < max) { step(0); n++; }
    if (core->busRead32(core, BLOCK + 0x20) == 2) {
        uint32_t r0 = core->busRead32(core, BLOCK + 0x1C);
        for (int i = 0; i < 0xC0; i++) core->rawWrite8(core, STUB + i, -1, under[i]);
        return say("OK r0=0x%08x frames=%d", r0, n);
    }
    if (core->busRead32(core, BLOCK + 0x20) == 0 && core->busRead32(core, cb1) == (STUB | 1)) core->rawWrite32(core, cb1, -1, old); // never started
    else callPending = 1;
    return say("TIMEOUT frames=%d call %s", n, args[1]);
}

// `battle`: no keys until the player must act, except A for text that waits for a button
static const char *battlestate(void) {
    static const char *const names[] = {"action", "move", "target", "switch", "yesno"};
    long max = num(1); struct funcs f[5];
    f[0].f[0] = ev("HandleInputChooseAction@battle_controller_player.o|1"); f[0].n = 1;
    f[1] = findfuncs("HandleInputChooseMove"); f[2] = findfuncs("HandleInputChooseTarget"); f[3] = findfuncs("HandleMoveSwitching"); f[4] = findfuncs("PlayerHandleYesNoInput");
    uint32_t inBattle = ev("gMain+0x439"), cb2 = ev("gMain+4"), main2 = ev("BattleMainCB2|1"), party = ev("CB2_UpdatePartyMenu|1"), bag = ev("CB2_Bag|1");
    uint32_t funcs = ev("gBattlerControllerFuncs"), printer = ev("sTextPrinters"), fade = ev("gPaletteFade+7"); int idle = 0, other = 0;
    for (int n = 0; ; n++) {
        uint32_t c = core->busRead32(core, cb2); const char *state = NULL; int battler = -1; unsigned key = 0;
        if (!(core->busRead8(core, inBattle) & 2)) state = "end";
        else if (c == main2) {
            for (int i = 0; i < 4 && !state; i++) for (int k = 0; k < 5; k++) if (isfunc(&f[k], core->busRead32(core, funcs + 4 * i))) { state = names[k]; battler = i; break; }
            int waits = core->busRead8(core, printer + 0x1B) && core->busRead8(core, printer + 0x1C) >= 1 && core->busRead8(core, printer + 0x1C) <= 3;
            if (++idle >= 24 && (waits ? idle % 24 < 4 : idle >= 300 && idle % 48 < 4)) key = 1;
            other = 0;
        } else if ((c == party || c == bag) && !(core->busRead8(core, fade) & 0x80)) state = c == party ? "party" : "bag";
        else if (++other > 600) state = "other";
        if (state) return say("OK state=%s battler=%d frames=%d", state, battler, n);
        if (n >= max) return say("TIMEOUT frames=%d battle", n);
        step(key);
    }
}

// Runs to the first instruction of FUNC (or any code address), in the middle of a frame.
// What a write changes then is seen by that very call; the next frame command finishes the frame.
static const char *runto(void) {
    uint32_t pc = (ev(arg(1)) & ~1u) + 2; long max = num(2), n = 0; struct ARMCore *cpu = core->cpu;
    core->setKeys(core, keysarg(3) | alsoHeld); uint32_t at = core->frameCounter(core);
    while (n < max) {
        ARMRun(cpu);
        if ((uint32_t)cpu->gprs[ARM_PC] == pc && cpu->executionMode == MODE_THUMB) return say("OK frames=%ld lr=0x%08x", n, cpu->gprs[14]);
        if (core->frameCounter(core) != at) { at = core->frameCounter(core); n++; frame++; }
    }
    return say("TIMEOUT frames=%ld runto %s", n, args[1]);
}

static struct VFile *slots[8]; static int frameskip;
static struct VFile *savestate(void) { // in memory
    struct VFile *vf = VFileMemChunk(NULL, 0);
    if (!vf || !mCoreSaveStateNamed(core, vf, SAVESTATE_SAVEDATA | SAVESTATE_RTC) || vf->size(vf) <= (ssize_t)core->stateSize(core)) { // the battery save follows the state
        if (vf) vf->close(vf);
        fail("%s: can't save the state", args[0]);
    }
    return vf;
}
static void writestate(const char *name) { // through memory: libmgba reports no error of the disk
    struct VFile *vf = savestate(); FILE *f = fopen(name, "wb"); if (!f) { vf->close(vf); fail("can't open %s", name); } size_t n = vf->size(vf); void *data = vf->map(vf, n, MAP_READ);
    if (!data || fwrite(data, 1, n, f) != n) { fclose(f); vf->close(vf); fail("can't write %s", name); }
    vf->unmap(vf, data, n); vf->close(vf); closefile(f, name);
}
static int loadstate(struct VFile *vf) { vf->seek(vf, 0, SEEK_SET); int ok = mCoreLoadStateNamed(core, vf, SAVESTATE_SAVEDATA | SAVESTATE_RTC); applyrtc(); return ok; }
static void setframeskip(int n) { mCoreConfigSetIntValue(&core->config, "frameskip", n); core->reloadConfigOption(core, "frameskip", NULL); }
static const char *is(const char *name) { return !strcmp(args[0], name) ? name : NULL; }
static uint32_t span(int i) { uint32_t n = ev(arg(i)); if (n > 4096) fail("%s: at most 4096 bytes", args[0]); return n; }

static const struct { const char *name; int most; } arities[] = { // how many arguments each command takes at most (`call` counts its own)
    {"rtc", 1}, {"run", 2}, {"press", 3}, {"rd", 2}, {"wr", 2}, {"r8", 2}, {"r16", 2}, {"r32", 2}, {"waitfor8", 5}, {"waitfor16", 5}, {"waitfor32", 4},
    {"waittask", 3}, {"waittaskgone", 3}, {"waittaskdata", 5}, {"task", 1}, {"tasks", 0}, {"sym", 1}, {"symat", 1}, {"battle", 1}, {"runto", 3},
    {"hash", 2}, {"hashvram", 0}, {"hashpal", 0}, {"snap", 1}, {"back", 1}, {"reset", 1}, {"frameskip", 1}, {"logs", 0}, {"wait", 1}, {"hold", 2}, {"tap", 1},
    {"taps", 2}, {"keys", 1}, {"mark", 1}, {"def", 2}, {"symbols", 1}, {"save", 1}, {"shot", 1}, {"state_save", 1}, {"state_load", 1}, {"peek8", 1}, {"peek16", 1},
    {"peek32", 1}, {"poke8", 2}, {"poke16", 2}, {"poke32", 2}, {"setbits8", 3}, {"orbyte_ptr", 3}, {"load", 2}, {"dump", 3}, {"expect32", 2}, {"expect8", 3},
    {"tapuntil32", 4}, {"tapuntiltask", 3}, {"walk", 2}, {"trace32", 2}, {"trace_off", 0}, {"sav_out", 1}, {"autobattle", 4},
};

// One command; NULL if there is none of that name.
static const char *docmd(char *line) {
    split(line); if (!numArgs) return say("ERR empty command");
    for (size_t i = 0; interactive && i < sizeof arities / sizeof *arities; i++) // most likely a path with a space in it
        if (is(arities[i].name) && numArgs - 1 > arities[i].most) fail("%s: too many arguments from %s on", args[0], args[arities[i].most + 1]);
    replyLen = 0;
    if (is("rtc")) { num(1); setrtc(args[1]); return say("OK"); }
    if (is("run")) { long n = num(1); unsigned k = keysarg(2); steps(k, n); return say("OK frame=%ld", frame); }
    if (is("press")) { unsigned k = keymask(arg(1)); int down = numArgs > 2 ? num(2) : 4, up = numArgs > 3 ? num(3) : 8; steps(k, down); steps(0, up); return say("OK frame=%ld", frame); }
    if (is("rd")) { uint32_t a = ev(arg(1)), n = span(2); say("OK "); for (uint32_t i = 0; i < n; i++) add("%02x", core->busRead8(core, a + i)); return reply; }
    if (is("wr")) {
        uint32_t a = ev(arg(1)); const char *h = arg(2); size_t n = strlen(h);
        if (n % 2 || n > 8192 || strspn(h, "0123456789abcdefABCDEF") != n) fail("wr: bad hex");
        for (size_t i = 0; i < n; i += 2) { char x[3] = {h[i], h[i + 1], 0}; core->rawWrite8(core, a + i / 2, -1, strtoul(x, 0, 16)); }
        return say("OK");
    }
    if (is("r8") || is("r16") || is("r32")) {
        int size = atoi(args[0] + 1) / 8; uint32_t a = ev(arg(1)); long n = numArgs > 2 ? num(2) : 1; if (n * size > 4096) fail("%s: at most 4096 bytes", args[0]);
        say("OK"); for (int i = 0; i < n; i++) add(" 0x%x", readn(a + i * size, size)); return reply;
    }
    if (is("waitfor8") || is("waitfor16") || is("waitfor32")) {
        struct cond c = { .kind = MEMORY, .size = atoi(args[0] + 7) / 8 }; int i = 1; c.addr = parse(arg(i++)); c.mask = 0xFFFFFFFF;
        if (c.size < 4) c.mask = ev(arg(i++));
        const char *v = arg(i++); c.negate = *v == '!'; c.val = ev(v + c.negate); long max = num(i++);
        return waitcond(&c, max, keysarg(i), args[1]);
    }
    if (is("waittask") || is("waittaskgone")) {
        struct cond c = { .kind = is("waittask") ? TASK : TASK_GONE, .table = ev("gTasks"), .val = ev(arg(1)) }; long max = num(2);
        return waitcond(&c, max, keysarg(3), args[1]);
    }
    if (is("waittaskdata")) {
        struct cond c = { .kind = TASK_DATA, .table = ev("gTasks"), .val = ev(arg(1)), .idx = num(2), .mask = num(3) }; long max = num(4);
        return waitcond(&c, max, keysarg(5), args[1]);
    }
    if (is("task")) {
        uint32_t t = ev("gTasks"); int i = findtask(t, ev(arg(1))); if (i < 0) return say("OK none");
        say("OK id=%d d=", i); for (int k = 0; k < 16; k++) add(k ? ",%d" : "%d", (int16_t)core->busRead16(core, t + 40 * i + 8 + 2 * k)); return reply;
    }
    if (is("tasks")) { uint32_t t = ev("gTasks"); say("OK"); for (int i = 0; i < 16; i++) if (core->busRead8(core, t + 40 * i + 4)) add(" 0x%08x", core->busRead32(core, t + 40 * i)); return reply; }
    if (is("sym")) { char name[256]; snprintf(name, sizeof name, "%s", arg(1)); struct sym *s = findsym(name); return say("OK 0x%08x size=%u", s->val, s->size); }
    if (is("symat")) {
        uint32_t a = ev(arg(1)) & ~1u; struct sym *best = NULL;
        for (int i = 0; i < numSyms; i++) if (!syms[i].isDef && syms[i].val <= a && (!best || syms[i].val > best->val || (syms[i].val == best->val && syms[i].size > best->size)) && syms[i].val >> 24 == a >> 24) best = &syms[i];
        return best ? say("OK %s+0x%x", best->name, a - best->val) : say("OK ?+0x%x", a);
    }
    if (is("call")) return callfunc();
    if (is("battle")) return battlestate();
    if (is("runto")) return runto();
    if (is("hash")) { uint32_t a = ev(arg(1)), n = ev(arg(2)); return say("OK %08x", hashmem(a, n)); }
    if (is("hashvram")) return say("OK %08x", hashvram());
    if (is("hashpal")) return say("OK %08x", hashmem(0x05000000, 0x400));
    if (is("snap") || is("back")) {
        long i = num(1); if (i < 0 || i > 7) fail("%s: slots are 0 to 7", args[0]);
        if (is("snap")) { struct VFile *vf = savestate(); if (slots[i]) slots[i]->close(slots[i]); slots[i] = vf; return say("OK"); }
        if (!slots[i]) fail("back: slot %ld is empty", i);
        if (!loadstate(slots[i])) fail("back: can't load slot %ld", i);
        callPending = 0; return say("OK");
    }
    if (is("reset")) { if (!insertsave(numArgs > 1 ? args[1] : NULL)) fail("can't load save %s", args[1]); core->reset(core); applyrtc(); callPending = 0; return say("OK"); }
    if (is("frameskip")) { frameskip = num(1); setframeskip(frameskip); return say("OK"); }
    if (is("logs")) { say("OK %d %s", logLines, logText); logLen = 0; logLines = 0; *logText = 0; return reply; }
    if (!interactive) return NULL;

    // The script commands
    if (is("wait")) { long n = num(1); steps(0, n); return say("OK frame=%ld", frame); }
    if (is("hold")) { unsigned k = keymask(arg(1)); long n = num(2); steps(k, n); return say("OK frame=%ld", frame); }
    if (is("tap") || is("taps")) { unsigned k = keymask(arg(1)); long n = is("taps") ? num(2) : 1; while (n-- > 0) { steps(k, 4); steps(0, 8); } return say("OK frame=%ld", frame); }
    if (is("keys")) { alsoHeld = keysarg(1); return say("OK"); }
    if (is("mark")) return say("OK frame=%ld", frame);
    if (is("def")) { uint32_t v = ev(arg(2)); addsym(args[1], v, 0, 1); return say("OK"); }
    if (is("symbols")) { loadsyms(arg(1)); return say("OK"); }
    if (is("save")) fail("save: the game has already started (use reset FILE)");
    if (is("shot")) {
        arg(1);
        if (frameskip) { // the picture is stale: draw the next frame, then go back
            struct VFile *vf = savestate(); setframeskip(0); core->setKeys(core, 0); core->runFrame(core); core->runFrame(core); shot(args[1]);
            loadstate(vf); vf->close(vf); setframeskip(frameskip);
        } else shot(args[1]);
        return say("OK");
    }
    if (is("state_save")) { writestate(arg(1)); return say("OK"); }
    if (is("state_load")) { struct VFile *vf = VFileOpen(arg(1), O_RDONLY); if (!vf) fail("can't open %s", args[1]); int ok = loadstate(vf); vf->close(vf); if (!ok) fail("can't load %s", args[1]); callPending = 0; return say("OK"); }
    if (is("peek8") || is("peek16") || is("peek32")) return say("OK 0x%x", readn(ev(arg(1)), atoi(args[0] + 4) / 8));
    if (is("poke8") || is("poke16") || is("poke32")) { uint32_t a = ev(arg(1)), v = ev(arg(2)); for (int i = 0; i < atoi(args[0] + 4) / 8; i++) core->rawWrite8(core, a + i, -1, v >> 8 * i & 0xFF); return say("OK"); }
    if (is("setbits8")) { uint32_t a = ev(arg(1)), m = ev(arg(2)), v = ev(arg(3)); core->rawWrite8(core, a, -1, (core->busRead8(core, a) & ~m) | v); return say("OK"); }
    if (is("orbyte_ptr")) { uint32_t a = ev(arg(1)), o = ev(arg(2)), v = ev(arg(3)); a = core->busRead32(core, a) + o; core->rawWrite8(core, a, -1, core->busRead8(core, a) | v); return say("OK"); }
    if (is("load")) { uint32_t a = ev(arg(2)); FILE *f = openfile(args[1], "rb"); int ch; while ((ch = fgetc(f)) != EOF) core->rawWrite8(core, a++, -1, ch); fclose(f); return say("OK"); }
    if (is("dump")) { uint32_t a = ev(arg(1)), n = ev(arg(2)); FILE *f = openfile(arg(3), "wb"); for (uint32_t i = 0; i < n; i++) fputc(core->busRead8(core, a + i), f); closefile(f, args[3]); return say("OK"); }
    if (is("expect32")) { uint32_t got = core->busRead32(core, ev(arg(1))), want = ev(arg(2)); return say(got == want ? "OK" : "FAIL got=0x%x want=0x%x", got, want); }
    if (is("expect8")) { uint32_t got = core->busRead8(core, ev(arg(1))) & ev(arg(2)), want = ev(arg(3)); return say(got == want ? "OK" : "FAIL got=0x%x want=0x%x", got, want); }
    if (is("tapuntil32")) { struct cond c = { .kind = MEMORY, .size = 4, .addr = parse(arg(1)), .mask = 0xFFFFFFFF, .val = ev(arg(2)) }; unsigned k = keymask(arg(3)); return waitcond(&c, num(4), k, args[1]); }
    if (is("tapuntiltask")) { struct cond c = { .kind = TASK, .table = ev("gTasks"), .val = ev(arg(1)) }; unsigned k = keymask(arg(2)); return waitcond(&c, num(3), k, args[1]); }
    if (is("walk")) { unsigned k = keymask(arg(1)); long n = num(2); return walk(k, n, 3000) ? say("OK frame=%ld", frame) : say("TIMEOUT frames=3000 walk %s", args[1]); }
    if (is("trace32")) { uint32_t a = ev(arg(1)); arg(2); if (numTraces == 16) fail("too many traces"); traces[numTraces].f = openfile(args[2], "w"); traces[numTraces++].addr = a; return say("OK"); }
    if (is("trace_off")) { while (numTraces) fclose(traces[--numTraces].f); return say("OK"); }
    if (is("sav_out")) { FILE *f = openfile(arg(1), "wb"); void *data = NULL; size_t n = core->savedataClone(core, &data); if (n) fwrite(data, 1, n, f); free(data); closefile(f, args[1]); if (!n) fail("sav_out: there is no save memory"); return say("OK size=%zu", n); }
    if (is("autobattle")) {
        long max = num(1); readbattleargs();
        FILE *f = battleArgs.file ? openfile(battleArgs.file, "w") : NULL; long from = frame;
        setframeskip(9); int ok = autobattle(max, f, battleArgs.info, battleArgs.held, battleArgs.period); setframeskip(frameskip); if (f) fclose(f);
        return ok ? say("OK frames=%ld", frame - from) : say("TIMEOUT frames=%ld autobattle", frame - from);
    }
    return NULL;
}

static int interact(int argc, char **argv) {
    const char *save = NULL; char md5[33];
    for (int i = 3; i < argc; i++) {
        if (i + 1 == argc) { fprintf(stderr, "bad option %s\n", argv[i]); return 2; }
        if (!strcmp(argv[i], "--symbols")) loadsyms(argv[++i]);
        else if (!strcmp(argv[i], "--map")) loadmap(argv[++i]);
        else if (!strcmp(argv[i], "--save")) save = argv[++i];
        else if (!strcmp(argv[i], "--rtc")) setrtc(argv[++i]);
        else if (!strcmp(argv[i], "--stub")) loadstub(argv[++i]);
        else { fprintf(stderr, "bad option %s\n", argv[i]); return 2; }
    }
    if (!insertsave(save)) { fprintf(stderr, "can't load save %s\n", save); return 2; }
    md5file(argv[1], md5); core->reset(core); applyrtc(); interactive = 1;
    printf("READY gbarun 2 mgba=%s mcore=%zu rom=%s\n", projectVersion, sizeof(struct mCore), md5); fflush(stdout);
    char *line = NULL; size_t cap = 0; ssize_t n;
    while ((n = getline(&line, &cap, stdin)) >= 0) {
        if (n > 16384) puts("ERR line too long");
        else if (setjmp(onError)) printf("ERR %s\n", errorText);
        else { const char *r = docmd(line); if (r) puts(r); else printf("ERR unknown command %s\n", args[0]); }
        fflush(stdout);
    }
    core->deinit(core); return 0;
}


int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: gbarun ROM SCRIPT\n       gbarun ROM -i [--symbols NM.txt] [--map LINK.map] [--save FILE] [--rtc MS] [--stub FILE]\n"); return 1; }
    int talk = !strcmp(argv[2], "-i");
#ifdef __linux__
    if (talk) prctl(PR_SET_PDEATHSIG, SIGKILL); // in the middle of a long wait too, when whoever reads the answers is gone
#endif
    mLogSetDefaultLogger(&logger);
    core = mCoreFind(argv[1]); if (!core || !core->init(core)) { fprintf(stderr, "can't load %s\n", argv[1]); return talk ? 2 : 1; }
    mCoreInitConfig(core, NULL);
    core->desiredVideoDimensions(core, &W, &H);
    buf = calloc(W * H, sizeof(color_t)); core->setVideoBuffer(core, buf, W);
    if (!mCoreLoadFile(core, argv[1])) { fprintf(stderr, "load failed\n"); return talk ? 2 : 1; }
    if (getenv("GBARUN_RTC_MS")) setrtc(getenv("GBARUN_RTC_MS"));
    if (talk) return interact(argc, argv);
    FILE *s = fopen(argv[2], "r"); char line[1024]; int reset = 0;
    insertsave(NULL);
    if (!s) { fprintf(stderr, "can't open %s\n", argv[2]); return 1; }
    while (fgets(line, sizeof line, s)) {
        char *h = strchr(line, '#'); if (h) *h = 0;
        char cmd[64] = {0}, a[256] = {0}, b[256] = {0}, c[256] = {0}, d[64] = {0};
        int n = sscanf(line, "%63s %255s %255s %255s %63s", cmd, a, b, c, d);
        if (n < 1) continue;
        if (!strcmp(cmd, "save")) { if (reset) fail("save: the game has already started"); if (!insertsave(a)) { fprintf(stderr, "can't load save %s\n", a); return 1; } continue; }
        if (!strcmp(cmd, "symbols")) { loadsyms(a); continue; }
        if (!strcmp(cmd, "def")) { addsym(a, ev(b), 0, 1); continue; }
        if (!reset) { core->reset(core); reset = 1; }
        if (!strcmp(cmd, "wait")) steps(0, atoi(a));
        else if (!strcmp(cmd, "hold")) steps(keymask(a), atoi(b));
        else if (!strcmp(cmd, "tap")) { steps(keymask(a), 4); steps(0, 8); }
        else if (!strcmp(cmd, "taps")) { for (int i = 0; i < atoi(b); i++) { steps(keymask(a), 4); steps(0, 8); } }
        else if (!strcmp(cmd, "keys")) alsoHeld = *a ? keymask(a) : 0;
        else if (!strcmp(cmd, "shot")) { shot(a); printf("[%ld] shot %s\n", frame, a); }
        else if (!strcmp(cmd, "mark")) printf("[%ld] mark %s\n", frame, a);
        else if (!strcmp(cmd, "state_save")) { split(line); writestate(a); printf("[%ld] state_save %s\n", frame, a); }
        else if (!strcmp(cmd, "state_load")) { struct VFile *vf = VFileOpen(a, O_RDONLY); int ok = vf && mCoreLoadStateNamed(core, vf, SAVESTATE_SAVEDATA|SAVESTATE_RTC); if (vf) vf->close(vf); printf("[%ld] state_load %s %s\n", frame, a, ok ? "ok" : "FAIL"); if (!ok) failed = 1; applyrtc(); }
        else if (!strcmp(cmd, "peek8")) printf("[%ld] peek8 %s = 0x%02x\n", frame, a, core->busRead8(core, ev(a)));
        else if (!strcmp(cmd, "peek16")) printf("[%ld] peek16 %s = 0x%04x\n", frame, a, core->busRead16(core, ev(a)));
        else if (!strcmp(cmd, "peek32")) printf("[%ld] peek32 %s = 0x%08x\n", frame, a, core->busRead32(core, ev(a)));
        else if (!strcmp(cmd, "poke8")) core->rawWrite8(core, ev(a), -1, ev(b));
        else if (!strcmp(cmd, "poke16")) core->rawWrite16(core, ev(a), -1, ev(b));
        else if (!strcmp(cmd, "poke32")) core->rawWrite32(core, ev(a), -1, ev(b));
        else if (!strcmp(cmd, "setbits8")) { uint32_t ad = ev(a), m = ev(b); core->rawWrite8(core, ad, -1, (core->busRead8(core, ad) & ~m) | ev(c)); }
        else if (!strcmp(cmd, "load")) { FILE *i = fopen(a, "rb"); uint32_t ad = ev(b); int ch; if (!i) { fprintf(stderr, "can't open %s\n", a); return 1; } while ((ch = fgetc(i)) != EOF) core->rawWrite8(core, ad++, -1, ch); fclose(i); }
        else if (!strcmp(cmd, "dump")) { uint32_t ad = ev(a); int len = ev(b); FILE *o = openfile(c, "wb"); for (int i = 0; i < len; i++) fputc(core->busRead8(core, ad+i), o); fclose(o); }
        else if (!strcmp(cmd, "trace32")) { if (numTraces == 16) { fprintf(stderr, "too many traces\n"); return 1; } traces[numTraces].addr = ev(a); traces[numTraces].f = openfile(b, "w"); numTraces++; }
        else if (!strcmp(cmd, "trace_off")) { while (numTraces) fclose(traces[--numTraces].f); }
        else if (!strcmp(cmd, "waitfor32") && *b != '!' && !*d) { uint32_t ad = ev(a), v = ev(b); int mx = atoi(c), i = 0; while (core->busRead32(core, *a == '*' ? ev(a) : ad) != v && i < mx) { step(0); i++; } if (i < mx) printf("[%ld] waitfor32 %s hit\n", frame, a); else timeout(cmd, a); }
        else if (!strcmp(cmd, "tapuntil32")) { uint32_t ad = ev(a), v = ev(b); unsigned k = keymask(c); int mx = atoi(d), i = 0; while (core->busRead32(core, *a == '*' ? ev(a) : ad) != v && i < mx) { step(i % 24 < 4 ? k : 0); i++; } if (i < mx) printf("[%ld] tapuntil32 %s hit\n", frame, a); else timeout(cmd, a); }
        else if (!strcmp(cmd, "tapuntiltask")) { uint32_t v = ev(a); unsigned k = keymask(b); int mx = atoi(c), i = 0; while (!taskactive(v) && i < mx) { step(i % 24 < 4 ? k : 0); i++; } if (i < mx) printf("[%ld] tapuntiltask %s hit\n", frame, a); else timeout(cmd, a); }
        else if (!strcmp(cmd, "walk")) { if (!walk(keymask(a), atoi(b), 3000)) timeout(cmd, a); }
        else if (!strcmp(cmd, "autobattle")) { split(line); readbattleargs();
            FILE *m = battleArgs.file ? openfile(battleArgs.file, "w") : NULL; drawframes(0); int ok = autobattle(atoi(a), m, battleArgs.info, battleArgs.held, battleArgs.period); drawframes(1); if (m) fclose(m); if (ok) printf("[%ld] autobattle done\n", frame); else timeout(cmd, a); }
        else if (!strcmp(cmd, "orbyte_ptr")) { uint32_t p = core->busRead32(core, ev(a)) + ev(b); core->rawWrite8(core, p, -1, core->busRead8(core, p) | ev(c)); }
        else if (!strcmp(cmd, "expect32")) { uint32_t got = core->busRead32(core, ev(a)), want = ev(b); printf("[%ld] expect32 %s = 0x%08x (want 0x%08x) %s\n", frame, a, got, want, got == want ? "OK" : "FAIL"); if (got != want) failed = 1; }
        else if (!strcmp(cmd, "expect8")) { uint32_t got = core->busRead8(core, ev(a)) & ev(b), want = ev(c); printf("[%ld] expect8 %s & %s = 0x%02x (want 0x%02x) %s\n", frame, a, b, got, want, got == want ? "OK" : "FAIL"); if (got != want) failed = 1; }
        else if (!strcmp(cmd, "sav_out")) { void *data; size_t sz = core->savedataClone(core, &data); FILE *o = openfile(a, "wb"); fwrite(data, 1, sz, o); fclose(o); free(data); }
        else { // the commands shared with interactive mode
            const char *r = docmd(line);
            if (!r) { fprintf(stderr, "unknown cmd %s\n", cmd); failed = 1; }
            else { printf("[%ld] %s %s\n", frame, cmd, r); if (strncmp(r, "OK", 2)) failed = 1; }
        }
        fflush(stdout);
    }
    core->deinit(core); return failed;
}
