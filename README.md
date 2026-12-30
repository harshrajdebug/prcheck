# prcheck

[![test](https://github.com/harshrajdebug/prcheck/actions/workflows/test.yml/badge.svg)](https://github.com/harshrajdebug/prcheck/actions/workflows/test.yml)

Check a pull request before you open it.

- **Rules:** what does the project say about AI tools, sign-off, issues and changelogs?
- **Stats:** how many outside pull requests does it merge, and how fast?
- **Template:** does your description have the sections of the project's template?
- **Length:** is your description as long as the ones the project merges?
- **Search:** did somebody already report or fix the same thing?

It uses the GitHub API through the [`gh`](https://cli.github.com) command, and only reads. It never posts anything.

## Install

You need Python 3.9 or later, and `gh` signed in (`gh auth login`). There's nothing else to install: download the `prcheck` file, make it executable and put it in your `PATH`.

## Use

Run all of the checks, with some words that describe your change:

```
prcheck all OWNER/REPO description.md "retry timeout" backoff
```

Or run one of them:

| Command | What it does |
| --- | --- |
| `prcheck rules OWNER/REPO` | Finds the contributing guide, security policy, AI policy and pull request template, and shows the lines that matter most. Also counts how many recent commits are signed off. |
| `prcheck stats OWNER/REPO` | Shows how many outside pull requests were merged, and the median time it took. |
| `prcheck template OWNER/REPO description.md` | Lists the sections of the template that your description doesn't have. |
| `prcheck length OWNER/REPO description.md` | Says `LONG` if your text is more than 1.25 times the median. Change that with `--max-ratio`. |
| `prcheck search OWNER/REPO "retry timeout" backoff` | Lists the open, closed and merged pull requests and issues that contain each word or phrase. |

`stats` and `length` use the last 100 closed pull requests that were updated. They count the ones from people outside of the project, without bots and your own.

## Example

```
$ prcheck stats envoyproxy/envoy
Outside pull requests: 49 of 55 were merged (89%)
Half of the merged ones took less than 9.1 days
```

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | nothing to fix |
| 1 | look at this: missing sections, a long description, or something found by `search` |
| 2 | not enough to compare with, or wrong arguments |
| 3 | GitHub or the file can't be read |

`all` returns 1 if one of its checks does.

## Limits

These are quick checks. `rules` finds words, so it misses rules that are on another website or are worded differently. Projects that merge with their own tools can look like they close everything in `stats`. An empty search doesn't prove that nobody reported the problem. Still read the contributing guide.

## Tests

```
python3 -m unittest discover tests
```

## License

MIT
