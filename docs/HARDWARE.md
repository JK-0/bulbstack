# Hardware specification

A starting brief for a lighting manufacturer and a safety lab. It is not a
design, and it deliberately has no mains schematic: a qualified engineer must
own that part. Values marked * are targets to agree with them.

## Product

| Item | Requirement |
|---|---|
| Supply | 220-240V AC, 50 Hz |
| Base | B22 for India and the UK; E27 for most of the EU |
| Power* | 9W |
| Light output* | 810 lumens or more on white |
| White range | 2700-6500 K |
| Colour quality* | CRI 80 or more |
| Power factor* | 0.9 or more |
| Standby power* | Under 0.5W |
| Surge* | 2.5 kV or more; Indian mains is often rough |
| Lifetime* | 15,000 hours or more |

For the US, plan a separate 120V, 60 Hz, E26 version.

## Blocks

```mermaid
flowchart LR
    mains["230V mains"] --> protect["Fuse, surge and noise protection"]
    protect --> driver["AC-DC LED driver"]
    driver --> leds["LEDs: red, green, blue, cool, warm"]
    driver --> supply["3.3V supply"]
    supply --> module["ESP32-C3 module"]
    module -->|"5 PWM signals"| switches["LED current control"]
    switches --> leds
```

| Block | Requirement |
|---|---|
| Wi-Fi module | Ready-made ESP32-C3 module, 4 MB flash or more, rated to 105 C, with radio approvals for your target markets |
| 3.3V supply | 500 mA peaks for Wi-Fi, stable at every dimming level |
| PWM inputs | Active high, 4 kHz, 13-bit. LEDs must stay off while the chip starts |
| LED current | Limited by hardware, whatever the firmware does |
| Heat | Independent hardware cut-off. The firmware limit is only a second layer |
| Antenna | Clear of metal and the heat sink; range measured in the finished bulb |
| Enclosure | Flame-retardant; no live part can be touched |
| Programming | Test pads used before final assembly, on an isolated supply only |

The firmware limits heat using the chip's own temperature sensor. Its limits
(90 C, 110 C, 115 C) are placeholders to be set from measurements.

## Questions for the manufacturer

1. Do you already make a certified Wi-Fi RGB and white bulb that can run our firmware?
2. Which safety reports do you hold (IS 16102, IEC 62560, CB scheme), and for which exact model?
3. Can your certification cover our brand, and who holds the certificate?
4. What changes would need a new test? Ask about the module, antenna, driver and LEDs.
5. Can you flash a unique identity per bulb, print its label, and keep the keys secret? Our [factory app](../factory-app/README.md#make-a-batch-of-bulbs) supplies these as a file per batch.
6. What are the minimum order, tooling cost, sample cost and warranty terms?

Starting from an existing certified bulb is usually quicker and safer than a new design.

## Tests before mass production

| Test | Why |
|---|---|
| Insulation (hi-pot), on every bulb | Electric shock |
| Surge, high and low voltage, rapid switching | Survives real mains |
| Hot run in a closed fitting | Heat and fire |
| Long-life run on a sample | Warranty cost |
| Flicker at all brightness levels | Comfort, and EU rules |
| Radio range and noise | Works at home, and passes certification |
| Wi-Fi setup and update, on every batch | Returns |
