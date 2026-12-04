# menu2ics

Turns monthly school-menu PDFs into calendars (`.ics`), one per menu, and keeps them
updated when new PDFs arrive. The calendars can be shown with MagicMirror's
`calendar` module, Home Assistant or any calendar app.

## Layout

```txt
data/
  menus/
    menu-a/2026-10.pdf   # one folder per menu, one PDF per month: YYYY-MM.pdf
    menu-a/2026-11.pdf
    menu-b/2026-10.pdf
  ics/
    menu-a.ics           # every month of data/menus/menu-a/
    menu-b.ics
```

`data/` is local state: git ignores everything in it except the two empty folders.

- The folder name is the calendar name.
- The file name gives the month; if the PDF says its month (e.g. "OCTUBRE 2026"),
  it must match.
- Each school day becomes an all-day event. Its title is the menu items joined with
  `·` (e.g. `Bacalao ajoarriero · Fruta de temporada`), and its description has
  one item per line. Days without a menu are left out.
- Event IDs are stable (`2026-10-02@menu-b.menu2ics`), so a corrected PDF updates the
  events instead of duplicating them.

## Usage

```sh
uv sync
uv run menu2ics            # watch data/menus/ every hour, write to data/ics/, serve on port 8090
uv run menu2ics --once     # convert once and exit (e.g. from cron)
uv run menu2ics --menus /path/to/menus --out /path/to/ics --interval 300
```

Drop next month's PDF into its folder and the calendar is rebuilt on the next
check. A calendar is only rewritten when its folder's PDFs change (by content,
so copying a file that keeps an old date still counts) or when menu2ics itself
changes, so a parser fix reaches existing calendars. If a PDF cannot be read,
that calendar keeps its previous version and the error is logged once.

Remove a folder, or every PDF in it, and its calendar is removed too. Other
`.ics` files in the output folder are left alone, and nothing is removed while
the menus folder has no PDFs at all (e.g. a volume that is not mounted yet).

Logs use UTC timestamps. `--log-level` sets the level: `DEBUG` also logs every HTTP
request, `WARNING` keeps only problems (default: `INFO`).

## Serving the calendars over HTTP

While watching, `menu2ics` also serves the calendars, read-only, on port 8090
(`--once` does not serve). Use `--port` to pick another port:

```sh
uv run menu2ics --port 9000
```

| URL                                      |                                                     |
| ---------------------------------------- | --------------------------------------------------- |
| `http://<menu2ics-host>:8090/<name>.ics` | the calendar of `<menus>/<name>/` (`text/calendar`) |
| `http://<menu2ics-host>:8090/`           | a list of the calendars                             |

Calendars are read on every request, so a rebuilt one is served at once. They
carry `Last-Modified`, so a client that sends `If-Modified-Since` gets a `304`
instead of the same calendar again; `HEAD` works too. Anything other than a
`.ics` file directly in the output folder is a 404. There is no
authentication: keep the port on your local network.

### MagicMirror

One `calendar` module per menu, showing today and the next two days:

```js
{
  module: "calendar",
  header: "Menú A",
  position: "top_left",
  config: {
    maximumNumberOfDays: 3,
    calendars: [
      { name: "A", symbol: "utensils", url: "http://<menu2ics-host>:8090/menu-a.ics" }
    ]
  }
},
{
  module: "calendar",
  header: "Menú B",
  position: "top_right",
  config: {
    maximumNumberOfDays: 3,
    calendars: [
      { name: "B", symbol: "utensils", url: "http://<menu2ics-host>:8090/menu-b.ics" }
    ]
  }
}
```

The URL is fetched by MagicMirror's server, not the browser. If both run in the
same compose project, use the service name: `http://menu2ics:8090/menu-a.ics`.

## Container

```sh
cp .env.example .env         # optional: change the port, address or user
docker compose up -d --build # or: podman compose up -d --build
```

`compose.yaml` mounts `./data/menus` read-only and `./data/ics` for the output, and
publishes port 8090 on `BIND_ADDRESS` (`0.0.0.0`, the LAN, by default). Add PDFs to
`./data/menus/<name>/` on the host; the container picks them up within an hour.

The image is distroless (no shell) and runs as a non-root user: compose sets it to
`PUID:PGID` (`1000:1000` by default), which must be able to write `./data/ics`. The
container runs read-only, with no capabilities and `no-new-privileges`, and stops at
once on `docker stop`.

`menu2ics healthcheck` exits 0 while the calendars are being served; the image and
`compose.yaml` both use it as the health check (Podman ignores the image's own).

## Which PDFs work

PDFs with selectable text laid out as a Monday–Friday grid:

- weekday headers `Lunes` … `Viernes`;
- a day number in each cell, either as a big standalone number (`5`) or as
  `- Día 5 -`;
- the menu inside the cell. Nutrition lines (`Kcal:…`), dish markers (`.`, `*`,
  `E-`), allergen icons and the allergen legend are ignored. All-caps text is
  turned into sentence case.

Items are split where the cell has a vertical gap, a dish marker, or a line
that starts with a capital letter. A line still continues the previous dish when
one of them ends or starts with a connector (`de`, `y`, `con`, `c/`…) or it
starts in lower case. In all-caps text a single word left on the last line
(`MERLUZA EN SALSA` / `VERDE`) also continues the dish.

Scanned PDFs (images) are not supported.

## Development

```sh
uv run pytest
uv run ruff check && uv run ruff format --check
```

The tests use real menus in `tests/fixtures/`. CI runs both on every push and pull
request, plus hadolint and DCLint.

## License

[MIT](LICENSE)
