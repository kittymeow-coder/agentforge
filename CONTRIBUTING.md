# Contributing

Issues and pull requests are welcome, especially reproducible reports of
manifest mistakes, client format differences, and cross-platform path behavior.

1. Describe the user problem and expected behavior.
2. Add a regression test using a temporary directory or synthetic fixture.
3. Make the smallest clear change that addresses it.
4. Run `python -m unittest discover -s tests -v`.
5. Update the documentation if behavior or input format changes.

Do not include live secrets, private configs, personal paths or proprietary
project content in examples, issues or pull requests. Use fabricated values.
Avoid external dependencies until their benefit and license are evaluated.

Contributions are expected to be compatible with the repository's MIT license.
Do not submit code or assets you lack permission to license.
