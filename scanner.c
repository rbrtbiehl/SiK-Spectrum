// SPDX-License-Identifier: MIT
// Standalone Si1000 HM-TRP power survey. No telemetry application is linked.
// See target.h for HM-TRP wiring and receiver registers.
#include <stdint.h>
#include <stdbool.h>
#include "target.h"

#if BOARD_ID != 0x4e || !ENABLE_RFM50_SWITCH
#error This scanner is only for HM-TRP
#endif

#include "modes.h"

#ifdef SCANNER_TEST
#define ROM
static uint8_t transaction(uint8_t command, uint8_t data);
static void wait_ticks(uint16_t ticks);
static void uart(uint8_t byte);
static void stop(uint8_t reason);
#else
#define ROM __code
#include "hm_trp_io.h"
#endif

// Timer 2 at 24.5 MHz / 12. Round up and allow for a partial first tick.
static const ROM uint16_t settle[] = {8168u, 2043u, 1022u, 614u};
static const ROM uint8_t samples[] = {8, 2, 1, 1};
#define SPACING 1022u
#define BINS 105u

#define MODE RF_MODE
#define READY RF_OSC
#define RECEIVE (READY | RF_RX)
#define RF_RESET (READY | RF_RESET_BIT)

struct setting { uint8_t reg, value; };
static const ROM struct setting profile[] = {
    {RF_ENABLE1, 0},
    {RF_ENABLE2, 0},
    {RF_AUTO, 0}, // no automatic TX
    {RF_DATA, 0},              // no packet engine
    {RF_GPIO0, 0x15},           // HM-TRP RX switch
    {RF_GPIO1, 0x12},           // inactive TX state indicator
    {RF_LOAD, RF_CAP},
    {RF_MOD, 0x02},    // direct FSK, no FIFO
    {RF_FILTER, 0x83},          // AN440 nominal 269.3 kHz
    {RF_AFC, 0x04},  // no tracking or narrowing
    // SiK 915 table, 128 kbps column for dwn3_bypass=1 and ndec_exp=0.
    // The demodulated bit stream is never read.
    {RF_GEAR, 0x03},
    {RF_OSR, 0x5e},
    {RF_NCO2, 0x01},
    {RF_NCO1, 0x5d},
    {RF_NCO0, 0x86},
    {RF_GAIN1, 0x02},
    {RF_GAIN0, 0xbb},
    {RF_OFFSET1, 0},
    {RF_OFFSET2, 0},
    {RF_CHANNEL, 0},
    {RF_STEP, 0}
};
#define SETTINGS (sizeof profile / sizeof profile[0])

// Only these control values and tuning registers may change during a sweep.
// Explicit checks precede the table lookup so a profile mistake fails closed.
static bool permitted(uint8_t reg, uint8_t value)
{
    uint8_t i;
    switch (reg) {
    case MODE:
        return value == READY || value == RECEIVE || value == RF_RESET;
    case RF_AUTO:
    case RF_DATA:
    case RF_ENABLE1:
    case RF_ENABLE2:
        return value == 0;
    case RF_BAND:
        return value == 0x75 || value == 0x76;
    case RF_HIGH:
    case RF_LOW:
        return true;
    default:
        if (reg >= 0x7b || (reg >= 0x26 && reg <= 0x70)) return false;
        for (i = 0; i < SETTINGS; ++i)
            if (profile[i].reg == reg) return value == profile[i].value;
        return false;
    }
}

static uint8_t read_reg(uint8_t reg)
{
    if (reg >= 0x7f) stop(1); // prevent accidental write address or FIFO
    return transaction(reg, 0);
}

static void set_reg(uint8_t reg, uint8_t value)
{
    if (!permitted(reg, value)) stop(1);
    transaction(reg | 0x80, value);
    if (reg == MODE && value == RF_RESET) return; // self-clearing, wait for ready
    if (read_reg(reg) != value) stop(2);
}

static void start_radio(uint8_t band)
{
    uint8_t i, version;
    if (band != FREQ_915) stop(3);
    for (i = 0; i < 5; ++i) wait_ticks(20418u); // 50 ms at power up
    version = read_reg(RF_VERSION) & RF_VERSION_MASK;
    if ((read_reg(RF_TYPE) & RF_ID_MASK) != 8 ||
        (version != 6 && version != 7)) stop(4);
    read_reg(RF_INT1);
    read_reg(RF_INT2);
    set_reg(MODE, RF_RESET); // volatile RF peripheral only
    wait_ticks(40835u); // 20 ms before checking the ready interrupt
    if (IRQ || !(read_reg(RF_INT2) & RF_CHIPREADY))
        stop(5);
    set_reg(MODE, READY);
    for (i = 0; i < SETTINGS; ++i)
        set_reg(profile[i].reg, profile[i].value);
}

static void tune(uint8_t bin)
{
    uint16_t fc;
    if (bin >= BINS) stop(6);
    set_reg(MODE, READY);
    // AN440 73h-7Ah. High band with zero offset and zero hopping.
    // 20 MHz x (24 + fb + fc/64000). Carry into next band at 920 MHz.
    if (bin < 72u) {
        set_reg(RF_BAND, 0x75);
        fc = 6400u + 800u * bin;
    } else {
        set_reg(RF_BAND, 0x76);
        fc = 800u * (bin - 72u);
    }
    set_reg(RF_HIGH, fc >> 8);
    set_reg(RF_LOW, (uint8_t)fc);
    set_reg(MODE, RECEIVE);
    wait_ticks(settle[mode]);
}

static void check_rx(void)
{
    uint8_t status = read_reg(RF_STATUS);
    if ((status & (RF_STATE | RF_FREQERR)) != 1 ||
        read_reg(MODE) != RECEIVE ||
        read_reg(RF_AUTO) != 0) {
        set_reg(MODE, READY);
        stop(7);
    }
}

// Emit one contiguous frame with CRC-16/CCITT-FALSE, little-endian fields.
static uint8_t values[2*BINS];
static uint16_t crc;

static void emit(uint8_t b)
{
    uint8_t n;
    crc ^= (uint16_t)b << 8;
    for (n=0; n<8; ++n)
        crc = (crc & 0x8000u) ? (crc << 1) ^ 0x1021u : (uint16_t)(crc << 1);
    uart(b);
}

static void report(uint16_t sweep)
{
    uint8_t i;
    uart('R'); uart('X'); uart('4'); uart('!');
    crc = 0xffff;
    emit(mode); emit(remaining);
    emit((uint8_t)sweep); emit(sweep >> 8);
    emit(first_bin); emit(last_bin);
    for (i=first_bin; i<=last_bin; ++i) {
        emit(values[2*i]);
        if (mode < 2) emit(values[2*i+1]);
    }
    uart((uint8_t)crc); uart(crc >> 8);
}

static void measure(uint8_t bin)
{
    uint8_t i, raw = 0, peak = 0, count = samples[mode];
    uint16_t sum = 0;
    tune(bin);
    check_rx();
    for (i=0; i<count; ++i) {
        if (i) wait_ticks(SPACING);
        raw = read_reg(RF_RSSI);
        sum += raw;
        if (raw > peak) peak = raw;
    }
    check_rx();
    set_reg(MODE, READY);
    values[2*bin] = count == 8 ? sum >> 3 : count == 2 ? sum >> 1 : raw;
    values[2*bin+1] = peak;
}

static uint16_t scan_sweep(uint16_t sweep)
{
    uint8_t bin;
    for (bin=first_bin; bin<=last_bin; ++bin) measure(bin);
    report(sweep);
    advance_mode();
#ifndef SCANNER_TEST
    console();
#endif
    return (uint16_t)(sweep + 1u);
}

#ifndef SCANNER_TEST
void main(void)
{
    uint8_t band = BOARD_FREQUENCY_REG;
    uint16_t sweep = 0;
    hardware_init();
    reset_modes();
    start_radio(band);
    for (;;) sweep = scan_sweep(sweep);
}
#endif
