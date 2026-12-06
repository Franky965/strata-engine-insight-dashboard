# Contributing

Thanks for your interest in improving this project! Here's how to get started.

## Getting Started

1. Fork the repository and clone your fork.
2. Create a feature branch: `git checkout -b feature/my-change`
3. Make your changes, keeping the code style consistent with the existing code.
4. Run the smoke tests: `python3 tests/test_smoke.py`
5. Verify syntax: `python3 -m py_compile src/*.py`
6. Commit with a clear message and push to your fork.
7. Open a Pull Request against `main`.

## Code Style

- **Zero third-party dependencies**: this project intentionally uses only the Python standard library. Do not add external packages.
- **Python 3.7+**: avoid syntax or standard-library features newer than 3.7.
- Keep functions focused and documented with docstrings.
- Match the existing naming and formatting conventions.

## Reporting Issues

When filing an issue, include:

- Python version (`python3 --version`)
- Operating system
- The command you ran and the full error output
- Relevant log excerpts (please redact any private paths, tokens, or hostnames)

## Pull Request Guidelines

- One logical change per PR.
- Update `CHANGELOG.md` if your change is user-visible.
- Keep the README in sync if you change CLI flags, config fields, or API endpoints.
- Ensure `tests/test_smoke.py` still passes.

## License

By contributing, you agree that your contributions will be licensed under the MIT License.