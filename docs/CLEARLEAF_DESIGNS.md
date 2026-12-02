# Clear Leaf desktop design previews

> Historical implementation record. For the current schema, defaults and evaluation limits, see [the scope audit](SCOPE_AUDIT_20261120.md) and [changelog](CHANGELOG.md). Development-only previews and screenshots are not included in this source package.

Workbench was selected and implemented in the working local application. See [the Workbench usage guide](WORKBENCH.md) and [current root design system](../DESIGN.md). These clickable alternatives remain historical comparison artifacts; Desk and Guide remain alternatives. Their synthetic browser-storage workflows are separate from the real app's local processing and saved data.

## Open the previews

Open the gallery (`../designs/clearleaf/index.html`, development artifact) directly from disk in a desktop browser. JavaScript must be enabled. All HTML, CSS, JavaScript, icons, and the transparent leaf logo are local; there are no frontend runtime dependencies, font downloads, CDNs, or model calls.

When the owned preview server is running, the same gallery is available at [localhost](http://127.0.0.1:8768/). A server is optional. The portable package is `designs/Clear-Leaf-Desktop-Concepts.zip`; extract it before opening `index.html`.

| Alternative | Open | Distinct behavior |
| --- | --- | --- |
| Workbench | workbench.html (`../designs/clearleaf/workbench.html`, development artifact) | Persistent intake queue and compact evidence inspector |
| Desk | desk.html (`../designs/clearleaf/desk.html`, development artifact) | Warm open workspace with facing document and details |
| Guide | guide.html (`../designs/clearleaf/guide.html`, development artifact) | Attach / Review / Save path and centered review canvas |

The supported scope is desktop only: 1280×900, 1440×1000, and 1920×1080. Narrow-screen fallbacks are incidental.

## Try the workflow

1. Open a synthetic referral and inspect the outstanding information.
2. Follow a field's Source action to reveal its highlighted evidence; change source documents or zoom as needed.
3. Edit a field, apply or cancel the correction, and save reviewed.
4. Reopen the design to check the locally saved review. A later correction invalidates review until it is saved again.
5. Try Copy summary or Export request. Both use synthetic data. Export downloads a text file; nothing is sent.
6. Open New referral / Attach and choose or drop local files. Only filenames are listed. No file contents are read, uploaded, or extracted; use the synthetic example to continue reviewing.

Reviewed and complete remain separate. A saved review may still show outstanding items. Browser storage is separate for Workbench, Desk, and Guide (`clearleaf-demo-{design}`), and separate browser origins or file-opening policies can give separate storage. Clearing site/browser data removes saved preview state. If storage is unavailable, the UI reports that the review was not saved. Clipboard behavior depends on browser permissions; the UI reports failure and points to text export.

## Design and logo records

The scoped design system (`../.impeccable/concepts/clearleaf/DESIGN.md`, development artifact) derives reusable tokens and variant differences from actual CSS. Its scoped sidecar (`../.impeccable/concepts/clearleaf/.impeccable/design.json`, development artifact) contains component previews, motion, breakpoints, and narrative extensions. These development records are outside the served preview directory and are not part of the public browser package.

The approved leaf logo (`../designs/clearleaf/assets/clear-leaf-mark.png`, development artifact) is a transparent 1254×1254 PNG generated through the built-in image tool. Its exact generation prompt is embedded under PNG metadata key `impeccable:prompt` and preserved in logo-prompt.txt (`../.impeccable/concepts/clearleaf/logo-prompt.txt`, development artifact). No raster design comps were used.

The original contract (`../.impeccable/concepts/clearleaf/brief.md`, development artifact) and preview surface record (`../.impeccable/surfaces/designs-clearleaf-index-html.md`, development artifact) preserve the comparison's historical scope. The later implementation contract (`../.impeccable/surfaces/app-py.md`, development artifact) records the user's Workbench selection. Root product-schema drift remains unrepaired. Preview verification establishes no extraction accuracy or measured time-savings claim.

