# MC User Sniper

Just a small thing that checks if Minecraft (Java) usernames look "free" by asking Mojang's public API. No account needed. Don't treat it as gospel—Mojang has extra rules, cooldowns, all that.

**Run the interactive checker (random names, saves hits to `output.txt`):**
```bash
python checker.py
```

Every time you run it, the list of random names is new. Type `1` at the first prompt if you want to nuke the old `output.txt`.

**Check specific names you already have in mind:**
```bash
python check_mc_username.py name1 name2
```

You need Python 3. If you hammer the API, Mojang will tell you to chill (rate limits); bump the delay in `checker` if that keeps happening.
