# Contributing

Bug reports, fixes, documentation and test results from real boards are all welcome.

> **Safety first.** Never open a mains bulb or connect a computer to one. We don't accept
> designs for 230V circuits: that work belongs to a qualified engineer and a safety lab.

## Most useful right now

- Run the [firmware](firmware/README.md) on a real ESP32-C3 board and report what happened.
  Wi-Fi, Bluetooth and the LEDs have never been tested on hardware.
- Review the [control board](hardware/control-board/README.md), if you design electronics.
- Deploy the [AWS infrastructure](aws-cloud/README.md) in a trial account.

## Report a problem

Open an [issue](https://github.com/JK-0/esp32-smart-bulb/issues) with what you did, what you expected and
what you saw. Remove passwords, claim codes and keys from logs. Report security
problems [privately](SECURITY.md) instead.

## Change something

For a larger change, open an issue first, so that nobody works for nothing.

1. Fork the repository and create a branch.
2. Make the change, and update the guide next to it.
3. Run the tests for the part you changed:

   | Part | Test |
   |---|---|
   | Customer and factory apps | `./local/test.sh` |
   | Factory upload tool | `cd factory-upload && python -m unittest` |
   | Firmware | [Light test](firmware/README.md#tests), and `idf.py build` |
   | AWS | `terraform validate` and `terraform test`, after `terraform init -backend=false` |

4. Open a pull request. Say what you tested, and whether it was on a real board.

Never commit keys, batch ZIP files, `.env` or `.tfvars`. Your contribution is published under the [MIT licence](LICENSE).
