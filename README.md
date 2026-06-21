# 5GorNot
personal project revolving around the idea of efficient usage of Unlimited 5G data provided by several service providers in the market like Airtel, Jio etc.

Automatically prevents LTE data consumption by monitoring Airtel 5G state and blocking downloads when the device falls back to LTE.

## Features

- Real-time 5G/LTE detection via ADB
- Dual-SIM aware
- Hysteresis-based state machine
- Automatic block/unblock logic
- Logging

## Architecture

Phone
↓ USB + ADB
Python Detector
↓
State Machine
↓
Traffic Controller

## Status

- [x] Detector
- [x] State machine
- [ ] Traffic control
- [ ] Wireless mode
