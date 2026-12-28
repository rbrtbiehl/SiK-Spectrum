// SPDX-License-Identifier: MIT
// Profiles 0..3, command 4 runs nine frames of each, then restores selection.
static uint8_t selected, mode, remaining;
static void select_mode(uint8_t request)
{
    if (request == 4) {
        mode = 0;
        remaining = 9;
    } else if (request < 4) {
        mode = selected = request;
        remaining = 0;
    }
}

static void advance_mode(void)
{
    if (remaining && !--remaining) {
        if (++mode < 4) remaining = 9;
        else mode = selected;
    }
}

// Inclusive indices on the fixed 250 kHz grid. RAM only.
static uint8_t first_bin, last_bin;
static void select_range(uint16_t first, uint16_t last)
{
    if (first <= last && last <= 104 && !remaining) {
        first_bin = (uint8_t)first;
        last_bin = (uint8_t)last;
    }
}

// SDCC's generic paged XINIT uses P2, while Si1000 uses EMI0CN.
// Initialize both endpoints by full-address MOVX before scanning.
static void reset_modes(void)
{
    select_mode(0);
    select_range(0,104);
}
