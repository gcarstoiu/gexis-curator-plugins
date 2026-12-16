# gexis-curator plugin catalogue

The plugins by other authors that [gexis-curator](https://github.com/gcarstoiu/gexis-curator)
offers under **Plugins → Catalogue**.

**Listed means checked, not made or vouched for.** Every version passes the checks below
and is read by a person before the curator offers it. A plugin here is not part of the
curator: it is installed and run at the user's own risk and responsibility.

**A plugin runs inside the curator,** in its worker processes, with the curator's access to
the user's music folders. There is no sandbox around it. That is why every version is read
before it is listed, and why the reading asks more than whether the plugin works (below).

The decision behind it is
[decision 0030](https://github.com/gcarstoiu/gexis-curator/blob/main/docs/decisions/0030-a-plugin-catalogue.md).

## Getting a plugin listed

1. **Write the plugin** as the
   [plugin contract](https://github.com/gcarstoiu/gexis-curator/blob/main/docs/PLUGIN-CONTRACT.md)
   describes, in the `python` form. Try it first by placing its folder in the curator's
   plugins folder by hand.
2. **Package it** as a `.tar.gz` with `plugin.json` at its top and the plugin's other files
   beside it. The curator packs a folder the same way every time:

   ```sh
   python -m gexis_curator.packages <plugin folder> <id>-<version>.tar.gz
   ```

3. **Publish the package on a GitHub release** of the plugin's public source repository.
4. **Open a pull request here adding `plugins/<id>.json`**: one plugin per pull request,
   and nothing else in it.

   ```json
   {
     "id": "short-tracks",
     "name": "Short tracks",
     "summary": "Lists tracks shorter than a set length in the health report.",
     "author": "your-github-name",
     "source": "https://github.com/your-github-name/curator-short-tracks",
     "licence": "GPL-3.0-or-later",
     "versions": [
       {
         "version": "0.1.0",
         "url": "https://github.com/your-github-name/curator-short-tracks/releases/download/v0.1.0/short-tracks-0.1.0.tar.gz",
         "sha256": "…the package's SHA-256…",
         "size": 1234,
         "contract": 1,
         "curator": "0.1.0",
         "kinds": ["report_check"],
         "hosts": []
       }
     ]
   }
   ```

5. **The checks run** on the pull request (below). Fix what they report and push again.
6. **A person reads it**: the source at the release's tag, against the summary. The reading
   checks that the plugin
   - does what its summary says, and nothing else;
   - reaches outside hosts only through the HTTP client the curator hands it, and names
     every host it contacts;
   - writes no files and runs no programs: it proposes, and only the curator writes;
   - has a name that does not pass for the curator's own or for someone else's product.

   The maintainer merges a listing after a person has read it, and the catalogue is
   published soon after.

## The fields

| Field | What it holds |
|---|---|
| `id` | The plugin's id, as in its `plugin.json`: a-z, 0-9, `-` and `_`, starting with a letter, up to 40 characters. The file is named after it. The curator's own ids (`musicbrainz`, `acoustid`, `caa`, `gexis-player`, `lyrion`, `jellyfin`, `plex`), and any starting with `gexis` or `curator`, are not available. |
| `name` | As in `plugin.json`; at most 40 characters. |
| `summary` | One line on what it does, at most 140 characters, shown in the catalogue. |
| `author` | Your GitHub user name. |
| `source` | The plugin's public repository, `https://github.com/<owner>/<repo>`. |
| `licence` | The plugin's licence, as an SPDX expression, as in `plugin.json`. |
| `versions` | Every listed version, oldest first. |
| `versions[].version` | As in that package's `plugin.json`. |
| `versions[].url` | The `.tar.gz` on a release of `source`. |
| `versions[].sha256`, `size` | The package's SHA-256 (lower-case hex) and size in bytes, at most 20 MB. |
| `versions[].contract` | The plugin contract its `plugin.json` names. |
| `versions[].curator` | The lowest gexis-curator release it needs. |
| `versions[].kinds` | Its `plugin.json`'s `kinds`, in the same order. Shown in the catalogue. |
| `versions[].contacts` | Its `plugin.json`'s `contacts`, when it has one: who else it contacts, when its settings say so, such as `the services you set`. Shown before the install. |
| `versions[].hosts` | Its `plugin.json`'s `hosts`: every outside host, with its `per_second`; `[]` if it contacts none. Shown before the install. |

## What the checks do

- The entry's form, as the table says.
- Each new version is downloaded from its `url`; its size and SHA-256 must match the entry.
- **The curator's own package check** runs on it, the same code the curator runs on a
  download before it installs anything, so a listed version is one the curator would
  install. A package holds `plugin.json` at its top and plain files and folders: no links,
  no hidden files, no compiled code (`.so`, `.pyc` and the like, or any file that starts
  as a program does), at most 5,000 files and 100 MB unpacked. Its `plugin.json` must pass
  the curator's manifest check, be of the `python` form, and say what the entry says: id,
  name, version, licence, kinds, hosts and contract, a contract the curator serves.
- A version once listed never changes and is never removed, so the bytes a curator
  installs are the bytes that were read.

The checks run this repository's own tools as they are on `main`, with the curator from the
commit in `tools/curator-ref`; nothing from the pull request is run.

## A new version

Add it at the end of `versions` in a pull request, leaving the earlier ones as they are:
the curator reads the order as the versions' age. It is checked and read as the first one
was; the curator offers it as an update once it is published.

## Withdrawn and blocked

A version or a whole plugin can be **withdrawn**, no longer offered and marked on a curator
that has it, which keeps running it, or **blocked**, for a plugin found to do harm: also
switched off on every curator that has it, and its switch refused. Each carries its reason,
shown to the user.

## Plugins in their own container

Not listed yet. They come with a later version of the curator; the user will start such a
plugin's container, and the curator never gets access to Docker.

## How the catalogue reaches the curator

After a merge the catalogue is published as `catalogue.json`, with its signature as
`catalogue-<serial>.json.sig`, on this repository's release
[`index`](https://github.com/gcarstoiu/gexis-curator-plugins/releases/tag/index). Each
publish carries a serial one higher than the last. The curator checks the signature against
the catalogue key it carries, refuses a catalogue whose signature does not check out or
whose serial is lower than one it has accepted, says so on its Plugins page, and keeps the
last good copy, so an older catalogue cannot be passed off as the current one.

## For the maintainer

- `tools/catalogue.py`: an entry's form, and the index.
- `tools/check.py`: the pull request's check (`.github/workflows/check.yml`).
- `tools/publish.sh`: publishes after a merge, signed with the catalogue key;
  `--dry-run` builds and signs the next serial into `out/` only.
- `tools/curator-ref`: the commit of gexis-curator whose package check runs.
- Tests, with the curator at that commit installed: `PYTHONPATH=tools python -m pytest tools`.

## Licence

This repository, its tools and the entries, is under the GNU General Public License,
version 3 or later ([LICENSE](LICENSE)). A listed plugin keeps its own licence, the one its
entry names.
