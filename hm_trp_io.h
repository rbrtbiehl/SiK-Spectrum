// SPDX-License-Identifier: MIT
// HM-TRP only. Polled peripherals, local UART recovery.

__at(FLASH_SIGNATURE_BYTES) const __code uint8_t app_signature[2] = {FLASH_SIG0, FLASH_SIG1};

static uint16_t ticks(void)
{
    uint8_t hi, lo;
    do {
        hi = TMR2H;
        lo = TMR2L;
    } while (hi != TMR2H);
    return ((uint16_t)hi << 8) | lo;
}

static bool overflowed(void)
{
    if (!TF2H) return false;
    TF2H = 0;
    return true;
}

static bool pending(void) { return RI0; }
static uint8_t get_byte(void)
{
    uint8_t value = SBUF0;
    RI0 = 0;
    return value;
}

static void enter_loader(void)
{
    // Match this SiK 1.9 HM-TRP application's reserved code read.
    // FERROR reset is recognized by the resident loader. Never erase.
    (void)*(volatile const __code uint8_t *)0xfc00;
    for (;;) {}
}

static void uart(uint8_t byte);
#include "console.h"

// All delays shorter than one 16-bit Timer 2 period, including across wrap.
static void wait_ticks(uint16_t count)
{
    uint16_t start = ticks();
    while ((uint16_t)(ticks() - start) < count) listen_escape();
}

static void hardware_init(void)
{
    EA = 0;
    SFRPAGE = LEGACY_PAGE;
    PCA0MD &= ~0x40;
    FLSCL = 0x40;
    OSCICN = 0x8f;
    CLKSEL = 0;
    TR1 = 0;
    CKCON = 0x08; // Timer 1 SYSCLK, Timer 2 SYSCLK/12
    TMR2CN = 0;
    TMR2RLL = TMR2RLH = 0;
    TMR2CN = 0x04;
    VDM0CN = 0x80;
    wait_ticks(256);
    RSTSRC = 0x06; // enable VDD monitor and missing clock reset sources

    // Retain crossbar assignment of the HM-TRP bootloader. Release P0.2/CONFIG.
    P0MDOUT = 0x10;
    PIN_CONFIG = 1;
    P0SKIP |= 0x0c;
    P1SKIP = 0x78; // Si1000 section 21.14: skip P1.3, manual NSS1 and LEDs
    NSS1 = 1;
    LED_RADIO = LED_OFF;
    LED_BOOTLOADER = LED_OFF;
    P1MDOUT |= 0x75; // SPI clock, MOSI, select, LEDs
    SFRPAGE = CONFIG_PAGE;
    P0DRV = 0x10;
    P1DRV |= 0x75;
    SFRPAGE = LEGACY_PAGE;
    XBR0 = 0x01;
    XBR1 = 0x40;
    XBR2 = 0x40;

    TMOD = 0x20;
    TH1 = TL1 = 0x2b; // 24.5 MHz / 2 / 213, host 57600 8N1
    SCON0 = 0x10;     // REN0, polled only
    TR1 = 1;
    SPI1CFG = 0x40;
    SPI1CN = 0;
    SPI1CKR = 1;      // SYSCLK / 4 = 6.125 MHz
    SPI1EN = 1;
}

static void uart(uint8_t byte)
{
    uint16_t start = ticks();
    TI0 = 0;
    SBUF0 = byte;
    while (!TI0) {
        listen_escape();
        if ((uint16_t)(ticks() - start) >= 4096u) for (;;) {}
    }
}

static void stop(uint8_t reason)
{
    NSS1 = 1;
    uart('S'); uart('T'); uart('O'); uart('P'); uart(',');
    uart('0' + reason);
    uart('\r'); uart('\n');
    for (;;) console();
}

static uint8_t spi_byte(uint8_t byte)
{
    uint8_t guard = 255;
    SPIF1 = 0;
    SPI1DAT = byte;
    while (!SPIF1) {
        if (--guard == 0) stop(8);
    }
    if (WCOL1 || MODF1 || RXOVRN1) stop(8);
    return SPI1DAT;
}

static uint8_t transaction(uint8_t command, uint8_t data)
{
    uint8_t result;
    NSS1 = 0;
    spi_byte(command);
    result = spi_byte(data);
    NSS1 = 1;
    listen_escape();
    return result;
}
