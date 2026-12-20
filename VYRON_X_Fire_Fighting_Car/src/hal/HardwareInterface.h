#pragma once
/*
 * VYRON-X hardware abstraction layer.
 *
 * Include this single header to reach every portable hardware service:
 * GPIO, analog input, PWM, servo, modem UART, timing and the watchdog.
 * Shared modules include only the specific interface they need.
 */

#include "GpioInterface.h"
#include "AnalogInterface.h"
#include "PwmInterface.h"
#include "ServoInterface.h"
#include "TimerInterface.h"
#include "UartInterface.h"
#include "../core/Watchdog.h"
