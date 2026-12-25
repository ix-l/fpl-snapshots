# FPL deadline snapshots

Saves what the `fpl-gameweek-analyst` skill can see before each FPL deadline, so its
projections can be scored afterwards. The odds feed keeps no history; this repository is
the history.

## Set up (once, about five minutes)

1. Create a new GitHub repository. Public is simplest: scheduled runs are free on public
   repositories, a Claude session can clone it without sign-in, and it holds nothing private
   (published odds and public FPL data).
2. Add these files, keeping the paths: `snapshot.py`, `README.md` and
   `.github/workflows/snapshot.yml`.
3. In the repository: Settings -> Actions -> General -> Workflow permissions -> "Read and
   write permissions".
4. Actions tab -> "FPL snapshot" -> "Run workflow" with **force** ticked. A green run and a
   new file under `snapshots/` means it works. If the run is red, open it: the log names the
   source that refused the request.

After that it runs every hour and saves four snapshots per gameweek: 48, 24, 6 and 2 hours
before the deadline. About 0.3 MB each, so roughly 45 MB a season.

## Using them

Tell Claude the repository name when you ask how the model has been doing. The skill does:

```bash
git clone --depth 1 https://github.com/<you>/<repo> snaps
python $SKILL/scripts/backtest.py rebuild --snapshots snaps/snapshots --archive archive --data data
python $SKILL/scripts/backtest.py score --archive archive
```

`rebuild` re-runs the model on each gameweek's last snapshot before the deadline, exactly
as it would have run then. Because the raw inputs are kept, every later version of the
model can be re-scored on every gameweek saved, not only on the weeks after it was written.

## Things to know

- GitHub runs scheduled jobs late when it is busy, sometimes by half an hour. The windows
  are wide enough for that; the last one saves at the first run inside two hours of the
  deadline.
- GitHub switches scheduled workflows off after 60 days without a commit. The summer break
  is longer than that: re-enable it from the Actions tab in August.
- On a private repository the hourly check uses about 700 Actions minutes a month of the
  2,000 free ones.
- Change `WINDOWS` at the top of `snapshot.py` to save at other times.
