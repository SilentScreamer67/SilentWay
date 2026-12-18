# Silent Way

![Silent Way](specimens/hero.svg)

Condensed variable font with weights from 300 to 800, written in Python.

## Weights

![Weights](specimens/weights.svg)

## Characters

![Characters](specimens/alphabet.svg)

## Download

Font files are available on the [Releases](../../releases) page. For web use, place `SilentWay-Variable.woff2` next to [font.css](font.css):

```css
h1 {
  font-family: "Silent Way", sans-serif;
  font-weight: 600;
}
```

## Build

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run:

```sh
uv run build.py
uv run web.py
uv run specimens.py
```

## License

[SIL Open Font License 1.1](OFL.txt)
