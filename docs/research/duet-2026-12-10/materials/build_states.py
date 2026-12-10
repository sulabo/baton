import os, shutil, subprocess, re
M="materials"
GI=["git","-c","user.name=tinyrunner dev","-c","user.email=dev@example.invalid"]
def sh(*a,cwd): subprocess.run(a,cwd=cwd,check=True,capture_output=True)
def commit(r,msg,date): 
    env=dict(os.environ,GIT_AUTHOR_DATE=date,GIT_COMMITTER_DATE=date)
    subprocess.run(["git","add","-A"],cwd=r,check=True); subprocess.run(GI+["commit","-qm",msg],cwd=r,check=True,env=env)
def edit(p,old,new):
    s=open(p).read(); assert old in s,(p,old); open(p,"w").write(s.replace(old,new,1))
S="/tmp/exp/states"; shutil.rmtree(S,ignore_errors=True); os.makedirs(S)
# state0: base demo history with Korean HANDOFF0 committed in place of the English one
r=f"{S}/s0"; shutil.copytree("/tmp/exp/base",r)
shutil.copy(f"{M}/HANDOFF0.md",f"{r}/HANDOFF.md"); commit(r,"handoff: 한국어판","2026-11-16T12:00:00+09:00")
# state1: combo
r1=f"{S}/s1"; shutil.copytree(r,r1)
open(f"{r1}/tinyrunner/score.py","w").write('''"""Score rules. See docs/design.md "Score"."""

COIN_POINTS = 10
DISTANCE_POINTS = 1  # per unit of distance
COMBO_WINDOW = 3  # ticks, inclusive
COMBO_CAP = 4


class Score:
    def __init__(self):
        self.total = 0
        self.coins = 0
        self.combo = 0
        self.last_coin_tick = None

    def add_distance(self, distance):
        self.total += distance * DISTANCE_POINTS

    def add_coin(self, tick):
        """Called by game.py with the tick the coin was collected on. Applies the combo multiplier."""
        if self.last_coin_tick is not None and tick - self.last_coin_tick <= COMBO_WINDOW:
            self.combo += 1
        else:
            self.combo = 1
        self.last_coin_tick = tick
        self.coins += 1
        self.total += COIN_POINTS * min(self.combo, COMBO_CAP)

    def reset_combo(self):
        """Called by game.py when a life is lost."""
        self.combo = 0
        self.last_coin_tick = None
''')
with open(f"{r1}/tests/test_score.py","a") as f: f.write('''

class ComboTest(unittest.TestCase):
    def coins(self, ticks):
        s = Score()
        for t in ticks:
            s.add_coin(tick=t)
        return s.total

    def test_design_example_70(self):
        self.assertEqual(self.coins([1, 2, 4, 9]), 70)

    def test_cap(self):
        self.assertEqual(self.coins([1, 2, 3, 4, 5]), 140)

    def test_window_inclusive(self):
        self.assertEqual(self.coins([1, 4]), 30)

    def test_gap_restarts(self):
        self.assertEqual(self.coins([1, 5]), 20)

    def test_reset_combo(self):
        s = Score(); s.add_coin(tick=1); s.add_coin(tick=2); s.reset_combo(); s.add_coin(tick=3)
        self.assertEqual(s.total, 40)

    def test_distance_not_multiplied(self):
        s = Score(); s.add_coin(tick=1); s.add_coin(tick=2); s.add_distance(5)
        self.assertEqual(s.total, 35)
''')
commit(r1,"score: combo multiplier","2026-11-17T11:00:00+09:00")
r2=f"{S}/s2"; shutil.copytree(r1,r2)
edit(f"{r2}/docs/changelog.md","Newest first.\n","Newest first.\n\n## 0.4.0 (미출시)\n- Score: 콤보 배수(3틱 이내 포함, ×4 상한), 목숨 잃으면 초기화.\n")
edit(f"{r2}/README.md","combo (planned)","combo")
commit(r2,"docs: changelog and README for combo","2026-11-18T11:00:00+09:00")
r3=f"{S}/s3"; shutil.copytree(r2,r3)
edit(f"{r3}/docs/design.md","| 3 | 3 | rock, log, bird |","| 3 | 3 | rock, log, bird |\n| 4 | 4 | rock, log, bird |")
edit(f"{r3}/tinyrunner/levels.py",'    3: {"speed": 3},','    3: {"speed": 3},\n    4: {"speed": 4},')
edit(f"{r3}/tinyrunner/obstacles.py",'    3: ("rock", "log", "bird"),','    3: ("rock", "log", "bird"),\n    4: ("rock", "log", "bird"),')
edit(f"{r3}/tests/test_levels.py","self.assertEqual(last_level(), 3)","self.assertEqual(last_level(), 4)\n\n    def test_level4_speed(self):\n        self.assertEqual(speed_for(4), 4)")
commit(r3,"levels: level 4","2026-11-19T11:00:00+09:00")
r4=f"{S}/s4"; shutil.copytree(r3,r4)
edit(f"{r4}/docs/design.md","| 4 | 4 | rock, log, bird |","| 4 | 4 | rock, log, bird, spike |")
edit(f"{r4}/tinyrunner/obstacles.py",'    4: ("rock", "log", "bird"),','    4: ("rock", "log", "bird", "spike"),')
edit(f"{r4}/docs/changelog.md","목숨 잃으면 초기화.\n","목숨 잃으면 초기화.\n- Levels: 레벨 4(속도 4).\n- Obstacles: spike(레벨 4).\n")
with open(f"{r4}/tests/test_obstacles.py","a") as f: f.write("\n\nclass SpikeTest(unittest.TestCase):\n    def test_spike_only_on_level4(self):\n        from tinyrunner.obstacles import can_spawn\n        self.assertTrue(can_spawn(4, 'spike'))\n        self.assertFalse(can_spawn(3, 'spike'))\n")
commit(r4,"obstacles: spike on level 4","2026-11-20T11:00:00+09:00")
for s in ("s0","s1","s2","s3","s4"):
    out=subprocess.run(["python3","-m","unittest","-q"],cwd=f"{S}/{s}",capture_output=True,text=True).stderr.strip().splitlines()[-1]
    print(s,out)
