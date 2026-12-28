// SPDX-License-Identifier: MIT
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <string.h>
#define ROM
static bool tick, ready;
static unsigned resets, replies;
static uint8_t incoming;
static const char *line;
static bool overflowed(void) {
    bool result = tick || replies == 4;
    tick = false;
    return result;
}
static bool pending(void) { return ready || (replies == 4 && *line); }
static uint8_t get_byte(void) {
    if (!ready) return *line++;
    ready = false;
    return incoming;
}
static void uart(uint8_t b) {
    assert(replies < 4 && b == "OK\r\n"[replies]);
    ++replies;
}
static void enter_loader(void) { ++resets; }
#include "modes.h"
#include "console.h"

static void idle(unsigned n) {
    while (n--) { tick = true; console(); }
}
static void send_bytes(const char *s) {
    while (*s) {
        incoming = *s++;
        ready = true;
        listen_escape();
        assert(!ready);
    }
}
static void trial(unsigned before, const char *escape, unsigned after,
                  const char *cmd, unsigned ok, unsigned reset) {
    quiet = pluses = replies = resets = 0;
    line = cmd;
    idle(before);
    send_bytes(escape);
    idle(after);
    assert(replies == 4*ok && resets == reset);
    if (ok && !reset) {
        replies = 0;
        send_bytes("AT&UPDATE\r");
        idle(200);
        assert(!replies && !resets);
    }
}
int main(void) {
    reset_modes();
    const char valid[] = "AT&UPDATE\r";
    trial(33, "+++", 33, valid, 1, 1);
    trial(500, "+++", 33, valid, 1, 1);
    trial(32, "+++", 40, valid, 0, 0);
    trial(33, "+++", 32, valid, 0, 0);
    trial(33, valid, 99, valid, 0, 0);
    trial(33, "++++", 99, valid, 0, 0);
    trial(33, "+++\r", 99, valid, 0, 0);
    trial(33, "noise+++", 99, valid, 0, 0);
    trial(33, "++", 33, valid, 0, 0);
    send_bytes("+");
    idle(40);
    assert(!replies && !resets);
    trial(33, "+++", 33, "", 1, 0);
    trial(33, "+++", 33, "AT&UPDATE", 1, 0);
    trial(33, "+++", 33, "AT&UPDATE!\r", 1, 0);
    trial(33, "+++", 33, "AT&W\r", 1, 0);
    trial(33, "+++", 33, "RT&UPDATE\r", 1, 0);
    for (unsigned i=0; i<sizeof(valid)-1; ++i) {
        char changed[sizeof(valid)];
        memcpy(changed, valid, sizeof(valid));
        for (unsigned j=0; j<256; ++j) {
            if (j == (unsigned)valid[i]) continue;
            changed[i] = (char)j;
            trial(33, "+++", 33, changed, 1, 0);
        }
    }
    trial(33,"+++",33,"AT32\r",1,0);
    assert(mode == 2 && !remaining);
    trial(33,"+++",33,"AT34\r",1,0);
    assert(mode == 0 && remaining == 9);
    for (int i=0;i<36;++i) advance_mode();
    assert(mode == 2 && !remaining);
    trial(33,"+++",33,"AT35\r",1,0);
    trial(33,"+++",33,"AT31X\r",1,0);
    assert(mode == 2 && !remaining);
    trial(33,"+++",33,"AT4071073\r",1,0);
    assert(first_bin==71 && last_bin==73);
    trial(33,"+++",33,"AT4073071\r",1,0);
    trial(33,"+++",33,"AT4000105\r",1,0);
    trial(33,"+++",33,"AT4000999\r",1,0);
    trial(33,"+++",33,"AT400002a\r",1,0);
    trial(33,"+++",33,"AT4000020X\r",1,0);
    trial(33,"+++",33,"AT400002\r",1,0);
    assert(first_bin==71 && last_bin==73);
    select_mode(4);
    trial(33,"+++",33,"AT4000104\r",1,0);
    assert(first_bin==71 && last_bin==73);
    select_mode(0);
    trial(33,"+++",33,"AT4000104\r",1,0);
    assert(first_bin==0 && last_bin==104);
    return 0;
}
