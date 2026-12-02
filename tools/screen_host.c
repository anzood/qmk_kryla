// Copyright 2026 Anzood
// SPDX-License-Identifier: GPL-2.0-or-later

// Host harness for screen.c: reads "layer held sticky caps num" lines on
// stdin, prints each rendered frame as one line of hex.
#include <stdio.h>

#include "screen.h"

int main(void) {
    unsigned        layer, held, sticky, caps, num;
    static uint8_t  buf[SCREEN_BUF_SIZE];
    while (scanf("%u %u %u %u %u", &layer, &held, &sticky, &caps, &num) == 5) {
        screen_state_t s = {(uint8_t)layer, (uint8_t)held, (uint8_t)sticky, caps != 0, num != 0};
        screen_render(&s, buf);
        for (int i = 0; i < SCREEN_BUF_SIZE; i++) printf("%02x", buf[i]);
        putchar('\n');
    }
    return 0;
}
