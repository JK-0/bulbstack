# Launch plan: India first, then global

Researched on 1 January 2027, partly from consultants' sites. Rules change, so
confirm every item with an accredited lab before spending money. This is not legal advice.

## Stages

```mermaid
flowchart LR
    a["1. Prove it on a USB board"] --> b["2. Choose a manufacturer"]
    b --> c["3. Engineering samples"]
    c --> d["4. Certify for India"]
    d --> e["5. Pilot batch"]
    e --> f["6. India launch"]
    f --> g["7. One export market at a time"]
```

Move on only when:

| Stage | Done when |
|---|---|
| 1 | Firmware runs for two weeks on a USB board, including updates and Wi-Fi loss |
| 2 | You have quotes from three manufacturers and have checked their certificates |
| 3 | Samples pass the tests in the [hardware specification](HARDWARE.md) |
| 4 | Certificates name your exact model and brand |
| 5 | 100 to 500 bulbs in real homes show an acceptable failure rate |
| 6 | Support, returns and repairs to the cloud all work without you improvising |

## India

| Requirement | What we found |
|---|---|
| BIS registration | [LED lamps are on the compulsory list](https://www.bis.gov.in/product-certification/products-under-compulsory-certification/scheme-ii-registration-scheme) under IS 16102 (Part 1). Consultants say [the manufacturer applies](https://www.compliancecalendar.in/learn/bis-crs-certification-self-ballasted-led-lamps), separately for each brand |
| Wireless approval (WPC ETA) | [Granted on self-declaration](https://dot.gov.in/sites/default/files/OM%20dated%2009-09-2024%20on%20Issuance%20of%20Equipment%20Type%20Approval%20for%20License-Exempt%20Wireless%20Equipment%20Devices.pdf) for licence-exempt devices. One consultant says Wi-Fi bulbs need more, so ask the lab |
| BEE star label | [Compulsory for LED lamps](https://www.freepressjournal.in/business/government-mandates-star-labelling-for-more-appliances-from-january-1). A [stricter rating table](https://teamleaseregtech.com/updates/article/62124/bee-notified-the-revision-of-star-rating-criteria-and-energy-consumpti) applies from 1 January 2027, and a [QR code](https://www.tuvsud.com/en/knowledge-hub/technical-updates/consumer-products-and-retail-essentials/india-announcement-of-mandatory-implementation-of-qr-code-for-self-ballasted-led-lamp) is required |
| Not researched yet | GST, Legal Metrology labels, e-waste registration, data protection (DPDP Act), trademark |

Ask BEE or the lab how a colour-changing smart bulb is rated. We found nothing specific.

## Export markets

| Market | What we found | Ask the lab about |
|---|---|---|
| UK | The [PSTI rules](https://www.gov.uk/guidance/regulations-consumer-connectable-product-security) cover smart bulbs: no shared default passwords, a published security contact and update period, and a statement of compliance | UKCA or CE, energy label |
| EU | The Cyber Resilience Act requires [reporting of exploited flaws since 11 September 2026](https://digital-strategy.ec.europa.eu/en/policies/cra-reporting). [Most other duties start on 11 December 2027](https://www.skadden.com/insights/publications/2026/09/get-ready-reporting-faqs-and-checklist) | CE (safety, radio, cybersecurity), RoHS, WEEE, ecodesign and energy label, GDPR, an EU representative |
| US | The FCC has [two approval routes](https://www.fcc.gov/oet/ea). A pre-approved module helps, but the finished bulb still needs testing | FCC, UL or ETL safety, FTC energy label, state rules |

To export from India you also need an Import Export Code. Ask about the
**CB scheme**, which lets many countries reuse one safety report.

The UK is a practical first export market: it uses the same B22 base and a similar voltage.

## How this project helps

| Rule asks for | Already here | Still to do |
|---|---|---|
| No shared default passwords | Unique codes and certificates per bulb | |
| Security updates | Update system with rollback | Publish how long you will support each model |
| Way to report flaws | | Publish a security contact page and handle reports |
| Protected software | Production security settings | Try them on real chips |
| Deleting personal data | Account deletion | Privacy policy, data export |

## Before the first customer

- Email verification and password reset
- Your own phone app, or Matter support, including Wi-Fi setup
- Alexa and Google Home: each has its own certification. Matter may cover both
- An outside security test
- Product liability insurance, and a plan for recalling a faulty batch
- Your own brand name, trademark, design and packaging
