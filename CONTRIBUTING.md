# Contributing

Bug reports, ideas and pull requests are welcome. The issues marked [good first issue](https://github.com/nullrid3r/HeatMapHero/labels/good%20first%20issue) are a good place to start.

## Report a problem

Open an [issue](https://github.com/nullrid3r/HeatMapHero/issues/new/choose) and say which system you use and what you expected to happen. Before you post a screenshot or a log, remove your network name, IP addresses and anything else you would not want to be public.

## Change the code

1. Fork the repository and follow **Run from source** in the [README](README.md#run-from-source).
2. Make your change. The page in `web/` is plain HTML, CSS and JavaScript: edit a file and reload.
3. Run the tests with `python -m unittest discover -s tests`. They only cover part of the code, so try your change in the app too, and say in the pull request what you tried and on which system.

A few things to keep in mind:

- Text that people see is written in English and translated in `web/static/js/i18n.js`.
- Scans, floor plans and API keys live in `web_data/`, which Git ignores. Never commit them.
- For a large change, open an issue first so we can agree on the approach.

By contributing, you agree that your work is shared under the [MIT license](LICENSE).
