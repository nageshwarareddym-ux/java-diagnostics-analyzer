# Contributing

Use synthetic diagnostic files and isolated JVM fixtures. Run `python -m unittest discover -s tests -v`, add deterministic tests for parser changes, and explain the supported formats and limitations in your pull request. Never commit real heap/thread dumps, company logs, sensitive reports or credentials. Keep runtime dependencies minimal and the application local-only. Do not claim a retained-size or leak diagnosis from payload statistics.
