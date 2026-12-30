# prcheck

Check a pull request before you open it.

- **Length:** is your description as long as the ones the project merges?
- **Search:** did somebody already report or fix the same thing?

It uses the GitHub API through the [`gh`](https://cli.github.com) command, and only reads. It never posts anything.

## Install

You need Python 3.9 or later, and `gh` signed in (`gh auth login`). There's nothing else to install: download the `prcheck` file, make it executable and put it in your `PATH`.

## Use

```
prcheck length OWNER/REPO description.md
```

This compares your text with merged pull requests from people outside of the project, taken from the last 100 closed ones. Bots and your own pull requests don't count. It says `LONG` if yours is more than 1.25 times the median. Change that with `--max-ratio`.

```
prcheck search OWNER/REPO "retry timeout" backoff
```

This lists the open, closed and merged pull requests and issues that contain each word or phrase.

## Exit codes

| Code | `length` | `search` |
| --- | --- | --- |
| 0 | the length fits | nothing found |
| 1 | it's long | something found, read it first |
| 2 | fewer than 5 pull requests to compare with, or wrong arguments | wrong arguments |
| 3 | GitHub or the file can't be read | GitHub can't be read |

## Limits

A length that fits doesn't make a good description, and an empty search doesn't prove that nobody reported the problem. They're quick checks, so still read the project's contributing guide.

## Tests

```
python3 -m unittest discover tests
```

## License

MIT
