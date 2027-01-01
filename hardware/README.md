# Hardware specification

What a manufacturer needs to quote, design, build and test the bulb. Send them
this page.

We supply a design for the 3.3V [control board](control-board/README.md), still to be built and tested.
Everything else is a brief. It deliberately has no mains schematic: a qualified engineer
must design that part, and a safety lab must approve it.
Values marked * are our targets, to be agreed with you.

For a small LED board to develop the firmware on, see [`led-board/`](led-board/README.md).

- [Product](#product) · [Blocks](#blocks) · [Who does what](#who-does-what)
- [Control board](#control-board) · [LED channels](#led-channels) · [Power supply](#power-supply) · [Heat](#heat) · [Antenna](#antenna)
- [Programming and identity](#programming-and-identity) · [Label](#label)
- [Tests](#tests-before-mass-production) · [What to deliver](#what-to-deliver) · [Questions](#questions-for-the-manufacturer) · [Quotation](#quotation)

## Product

| Item | Requirement |
|---|---|
| Supply | 220-240V AC, 50 Hz |
| Base | B22 for India and the UK; E27 for most of the EU |
| Power* | 9W |
| Light output* | 810 lumens or more on white |
| White range | 2700-6500 K |
| Colours | Red, green and blue, mixed by the firmware |
| Colour quality* | CRI 80 or more on white |
| Power factor* | 0.9 or more |
| Standby power* | Under 0.5W, connected to Wi-Fi with the light off |
| Surge* | 2.5 kV or more; Indian mains is often rough |
| Lifetime* | 15,000 hours or more |
| Wireless | 2.4 GHz Wi-Fi; Bluetooth LE for setup only |
| Use with wall dimmers | Not supported. Say so on the box |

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

> **Treat every part inside the bulb as live**, including the 3.3V side, unless your
> engineer proves that the driver is isolated. Many bulb drivers are not.

## Who does what

| Work | Us | Manufacturer |
|---|---|---|
| Firmware, apps and cloud | Yes | |
| Bulb identities and label data | Yes | |
| Mains driver, LEDs, heat, housing | Agree | Design and build |
| Control board | [PCB design](control-board/README.md), V1 | Review, adapt and build |
| Uploading, labelling, testing every bulb | Factory app, and test limits with you | Do |
| Safety, radio and energy certificates | Brand owner; see the [launch plan](../docs/LAUNCH.md) | Tests, samples and reports |

## Control board

[![Front and back of the control board](control-board/control-board.svg)](control-board/README.md)

The [control board folder](control-board/README.md) has the circuit, Gerber files, parts list and
connector. Use it as it is, or build the same circuit into your own board. Either way,
your engineer approves the final circuit and values. Check it against Espressif's
[module datasheet](https://documentation.espressif.com/esp32-c3-mini-1_datasheet_en.pdf) and
[hardware design guidelines](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c3/index.html).

**Module:** ESP32-C3-MINI-1-**H4X** (4 MB flash, rated for 105 C surroundings). The N4X
version is rated only for 85 C. Another ESP32-C3 module with 4 MB flash also works;
its pin numbers differ. It needs radio approvals for your target markets.

| Module pin | Name | Connect to |
|---|---|---|
| 3 | 3V3 | 3.3V, with capacitors close to the pin |
| 1, 2, 11, 14, 36-53 | GND | Ground |
| 8 | EN | 10k to 3.3V, 1 uF to GND, test pad |
| 18 | GPIO 4 | PWM red |
| 19 | GPIO 5 | PWM green |
| 20 | GPIO 6 | PWM blue |
| 21 | GPIO 7 | PWM cool white |
| 16 | GPIO 10 | PWM warm white |
| 23 | GPIO 9 | 10k to 3.3V, test pad |
| 22 | GPIO 8 | 10k to 3.3V |
| 5 | GPIO 2 | 10k to 3.3V |
| 30, 31 | RXD0, TXD0 | Test pads |
| All others | | Leave open |

GPIO 2, 8 and 9 decide how the chip starts, so don't use them for anything else. If
the layout needs other PWM pins, tell us; it is a setting in the firmware.

## LED channels

| Item | What the firmware does | What the hardware must do |
|---|---|---|
| Signal | 3.3V PWM, high means on | Accept 3.3V logic |
| Frequency | 4 kHz on all channels, starting at the same moment | No visible flicker or audible noise |
| Resolution | 13 bits: one step is about 30 ns | Follow short pulses; see below |
| Total | On average, all five channels together never exceed 100% of one channel | Stay within the limit at any mix |
| During start | Pins are not driven yet | Keep all LEDs off: 10k to GND on every line |

Points that are easy to miss:

- **Peak current.** All channels switch on at the same moment in each cycle. With two or
  more in use, their currents add up for part of the cycle, although the average
  stays within 100%. Size the supply and its capacitors for that peak.
- **One channel can reach 100%.** At 2700 K, all the power goes to warm white, and at 6500 K
  to cool white. Each of them must carry the full power alone.
- **Lowest brightness** is about 1.5% in total, a pulse of about 3.7 microseconds. When
  two channels share it, the pulses are even shorter. Show us the light at 1%, in white and in colour.
- **Don't rely on the firmware for safety.** The hardware must limit the LED current even if
  all five pins stay high for ever.

Give us the measured light output and colour of each channel, so that we can tune white and colours.

## Power supply

| Item | Requirement |
|---|---|
| 3.3V supply | Stays between 3.0 and 3.6V, with peaks of 500 mA for Wi-Fi, at every brightness |
| LEDs fully off | 3.3V stays on, so that the bulb can be switched on from the app |
| Switching on | Light within 1 second*. 3.3V rises smoothly, without dips |
| Short mains dips* | 3.3V survives 20 ms. After a longer dip the bulb restarts and lights up, even if it was off |
| Switching off | 3.3V falls **to zero within 1 second*** |

The last point matters. Customers start Wi-Fi setup by switching the bulb off and on five
times quickly. If capacitors keep the chip running, those switches are not counted.

## Heat

| Chip temperature | What the firmware does |
|---|---|
| Up to 90 C | Full power |
| 90 to 110 C | Dims step by step, down to 20% |
| 115 C and above | Switches the LEDs off |

These limits are placeholders. We will set them with you from measurements of the chip,
LEDs, capacitors and housing, in a closed fitting at the highest room temperature you specify.
The bulb also needs an **independent hardware cut-off**; the firmware is only a second layer.

## Antenna

- Put the module at the edge of the board, with its antenna pointing away from the
  driver and heat sink, and outside the board if possible.
- No copper, parts or wires under or beside the antenna. Follow the keepout area in the datasheet.
- Espressif recommends at least 15 mm of free space around the antenna inside the
  housing. A bulb may not allow that, so **measure the range in the finished bulb**.
- No metal or metallic paint on the housing near the antenna.

## Programming and identity

Each bulb gets the same firmware, and **its own identity file**. Our
[factory app](../factory-app/README.md#make-a-batch-of-bulbs) supplies the
identities and labels as one ZIP file per batch of up to 200 bulbs.

```mermaid
flowchart TB
    zip["Batch ZIP from the factory app"] --> flash["Upload firmware and the bulb's own nvs.bin, before assembly"]
    flash --> match["Mark the board with the same bulb ID"]
    match --> assemble["Assemble, and attach the label with that ID"]
    assemble --> safety{"Safety and light tests passed?"}
    safety -->|no| scrap["Set aside, and tell us its ID to block it"]
    safety -->|yes| wifi["Connect to the test Wi-Fi"]
    wifi --> seen{"Shown as tested in the factory app?"}
    seen -->|no| scrap
    seen -->|yes| forget["Switch off and on five times to forget the Wi-Fi"]
    forget --> ready["Mark ready, pack and ship"]
```

| Test pad | Use |
|---|---|
| 3.3V, GND | Power from an **isolated** supply |
| TX, RX | Upload, through a 3.3V serial adapter |
| RESET, BOOT | Hold BOOT low, pulse RESET low, and the chip accepts an upload |

- Upload **before the mains part is connected**. Never connect a computer to a bulb on mains.
- Our [upload tool](../factory-upload/README.md) does this step: it gives each board an unused
  identity, checks it, and shows the matching label. It needs the RESET and BOOT pads.
- The ZIP holds private keys. Keep it on one computer, limit who can open it, and delete it
  when the batch is finished. Report any loss to us at once.
- Use each identity once. If a board is scrapped, its identity is scrapped too.
- Bulbs for sale also need the chip's [security settings](../firmware/README.md#production-security).
  They are permanent, so we will agree and rehearse that step together on spare boards.

## Label

The factory app creates `labels.html` to print, and `labels.csv` for a label printer.

| On the label | Why |
|---|---|
| QR code, about 20 mm wide* | Opens the customer app with the bulb already filled in |
| Bulb ID and claim code | To add the bulb by hand |
| Wi-Fi setup code | To connect the bulb to Wi-Fi |

- Put the codes where a shopper can't read them without opening the box. Whoever has them can add the bulb.
- The customer needs them again after installing the bulb, so also print them on a card in the box.
- The print must survive the bulb's heat. Scan a sample of every roll.
- Rating, safety marks, importer and energy label depend on the country. Your lab confirms
  them; see the [launch plan](../docs/LAUNCH.md).

## Tests before mass production

On samples, before we approve production:

| Test | Passes when |
|---|---|
| Insulation (hi-pot) and leakage | Meets the safety standard your lab applies |
| Surge, high and low voltage, rapid switching | Bulb still works, and nothing overheats |
| Hot run in a closed fitting | Every part stays within its rating |
| One LED, driver or capacitor failed on purpose | No fire, and no live part exposed |
| Long-life run on a sample | Agreed light output remains |
| Light output, colour and power | Matches the product table on every channel |
| Flicker at all brightness levels | Within the limits for your target markets |
| Radio range and noise | Works at home, and passes certification |
| Five quick switch-offs | Wi-Fi setup starts every time |
| Firmware update, and power cut during an update | Bulb still starts |

On **every** bulb:

| Test | Passes when |
|---|---|
| Insulation (hi-pot) | No breakdown |
| Power | Within the agreed range at full white |
| Light | All five channels work, and no flicker is visible |
| Wi-Fi and identity | Shown as tested in the factory app |
| Label | The QR code scans, and its ID matches the bulb |

Keep the results by bulb ID, so that a fault can be traced to a batch. "Tested" in the
factory app proves only the connection. **It is not a safety test.**

## What to deliver

| Stage | Please send us |
|---|---|
| Quotation | The filled-in [table below](#quotation), and existing certificates |
| Design | Schematic, board layout, parts list with second sources, isolation and heat calculations |
| Samples* | 20 bulbs, plus 5 control boards with open test pads that run from a low-voltage isolated supply |
| Approval | Test reports for the exact model, and one signed reference sample each |
| Production | Results per bulb ID, and the number of scrapped identities |

After approval, **no change without our written agreement**: module, LEDs, driver,
capacitors, housing or factory. Any of them can make a certificate invalid.

## Questions for the manufacturer

1. Do you already make a certified Wi-Fi RGB and white bulb that can run our firmware?
2. Which safety reports do you hold (IS 16102, IEC 62560, CB scheme), and for which exact model?
3. Can your certification cover our brand, and who holds the certificate?
4. What changes would need a new test? Ask about the module, antenna, driver and LEDs.
5. Can you flash a unique identity per bulb, print its label, and keep the keys secret?
6. Is your LED driver isolated? How do you protect workers while programming?
7. How do you measure the temperature of the chip and capacitors inside a closed fitting?
8. Who owns the design files and the moulds?
9. What is your failure rate on similar bulbs, and how do you handle returns?

Starting from an existing certified bulb is usually quicker and safer than a new design.

## Quotation

| Item | Your answer |
|---|---|
| Price per bulb at 500, 5,000 and 50,000 | |
| Minimum order | |
| Cost of moulds, tooling and test equipment | |
| Cost and time for samples | |
| Cost and time for certification, by country | |
| Time from order to shipping | |
| Warranty, and who pays for returns | |
| Price for uploading, labelling and testing each bulb | |
| Exceptions to this specification | |
