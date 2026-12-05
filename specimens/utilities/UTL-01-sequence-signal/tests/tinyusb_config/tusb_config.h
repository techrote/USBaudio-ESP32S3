#ifndef UTL01_TEST_TUSB_CONFIG_H
#define UTL01_TEST_TUSB_CONFIG_H

// Minimal TinyUSB configuration for the host-only tu_fifo regression.
// The queue itself is platform-independent; no USB device stack or RTOS is
// compiled into this native test.
#define CFG_TUSB_MCU OPT_MCU_NONE
#define CFG_TUSB_OS OPT_OS_NONE
#define CFG_TUSB_DEBUG 0

#endif
