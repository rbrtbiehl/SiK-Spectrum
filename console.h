// SPDX-License-Identifier: MIT
// Local UART only. One guarded escape authorizes one exact line.
// One Timer 2 overflow every ~32.1 ms. Discount the partial first period.
#define GUARD 33u
#define TIMEOUT 156u
static uint8_t quiet, pluses;

static void age_input(void)
{
    if (overflowed() && quiet < TIMEOUT) ++quiet;
}

// Frequent, nonblocking service during RF acquisition and row output.
static void listen_escape(void)
{
    age_input();
    if (pluses < 3 && quiet >= GUARD) pluses = 0;
    if (pending()) {
        if (get_byte() == '+' && pluses < 3 && (pluses || quiet >= GUARD))
            ++pluses;
        else
            pluses = 0;
        quiet = 0;
    }
}

// Only called between sweeps or while halted. No parser for settings or RF.
static void console(void)
{
    static const ROM uint8_t request[] = "AT&UPDATE\r";
    uint8_t pos = 0, choice = 255, b;
    listen_escape();
    if (pluses != 3 || quiet < GUARD) return;
    pluses = 0;
    uart('O'); uart('K'); uart('\r'); uart('\n');
    quiet = 0;
    while (quiet < TIMEOUT) {
        age_input();
        if (!pending()) continue;
        b = get_byte();
        if (pos == 2 && b == '3') {
            choice = 254;
            ++pos;
            continue;
        }
        if (choice == 254) {
            if (b < '0' || b > '4') break;
            choice = b - '0';
            continue;
        }
        if (choice < 5) {
            if (b == '\r') select_mode(choice);
            break;
        }
        if (b != request[pos]) break;
        if (++pos == sizeof(request)-1) {
            enter_loader();
            break;
        }
    }
    quiet = 0;
}
