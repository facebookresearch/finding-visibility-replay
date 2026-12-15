# Finding visibility replay

A finding can disappear from a report without the underlying condition changing.
This reader recounts one recorded scope control: four cases, each observed under
both a narrower and a broader view. It checks report visibility against the
separately recorded reference verdict for each case.

The reader does not find or validate vulnerabilities, run a scanner, or recreate
any program. It says nothing about prevalence or whether a closure policy works
better in deployment. See `DATA.md` for the exact population and field mapping.

## Run offline

Use Linux with unprivileged user and network namespaces and Python 3.12. There
are no third-party Python dependencies. Start in a clean extraction of exactly
this reader tree (no `.git` or generated files). `TREE.json` identifies all
members other than itself; use its SHA-256 from the reviewed source revision,
not an untrusted copy. `PIN` below is that trusted SHA-256.

```sh
unshare -Urn python3.12 -I -B replay.py verify --manifest-sha256 "$PIN"
unshare -Urn python3.12 -I -B replay.py replay --manifest-sha256 "$PIN"
unshare -Urn env PYTHONNOUSERSITE=1 python3.12 -B -m unittest -v test_replay
unshare -Urn python3.12 -I -B replay.py verify --manifest-sha256 "$PIN"
```

The commands write no result files. A bad pin, different inventory or malformed
record exits nonzero. If the network namespace cannot be created, the commands
fail rather than running without isolation. The CI workflow uses a Git archive
of the reviewed tree and runs the same verify–replay–test–verify sequence.

## License

The reader code uses the MIT license in [LICENSE](LICENSE). This candidate is not cleared for distribution.
