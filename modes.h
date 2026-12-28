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
