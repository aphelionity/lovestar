# lovestar

a personal terminal environment.

## requirements

- python 3.10+
- a terminal with curses support

No third-party Python packages are required for this first prototype.

## run from source

```bash
python -m lovestar.main
```

## install the `lovestar` command

From this directory:

```bash
python -m pip install .
lovestar
```

For a user-local installation, you can use:

```bash
python -m pip install --user .
```

Make sure your Python user script directory is on `PATH`.

## navigation

- `↑` / `↓` or `j` / `k`: move through modules
- `enter` / `space`: open selected module
- `1`–`7`: open a module directly
- `h`: return to home
- `q` / `esc`: quit

The current module screens are intentionally placeholders. This first milestone establishes the application shell and navigation.
