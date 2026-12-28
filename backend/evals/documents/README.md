# Sample documents

| File | Content |
| --- | --- |
| `hr-policy.pdf` | Employee handbook of a fictional company |
| `product-manual.pdf` | Manual of a fictional air purifier |
| `travel-policy-ar.pdf` | Arabic travel and purchasing policy of the same fictional company |
| `rfc7519.pdf` | The complete, unchanged text of [RFC 7519](https://www.rfc-editor.org/rfc/rfc7519), printed to PDF with its original pages and all notices |

RFC 7519 is Copyright (c) 2015 IETF Trust and the persons identified as the document
authors. It is not covered by this repository's license.

The first three are printed from `source/`. After changing one, print it again and check
that the pages in `../questions.json` are still right:

```bash
chrome --headless --no-pdf-header-footer --print-to-pdf=hr-policy.pdf source/hr-policy.html
```
