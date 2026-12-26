**English**　 · 　[简体中文](CHECK.zh-CN.md)　 · 　[日本語](CHECK.ja.md)

# Check a motion

`--check` reads a finished JSON clip and measures it against the floor and against gravity. Each line that finds something names the time to watch, so a report can say when a heel slides. An agent can read the same lines after it generates a motion.

```sh
python motion.py --check examples/walk.json
python motion.py --check local/hello-21.json --out local/hello-check.json
```

```text
walk.json | 4.00 s | 241 frames at 60 fps
slide    no heel or ball travels over 1.0 cm while down (16 plants, most 0.1 cm)
pop      every joint keeps to the path its neighbouring frames trace (most 0.4 cm off)
fingers  no digit turns over 120 degrees from rest (most 22)
fall     the mass centre drops at 0.2 g at most (free fall is 1 g)
load     the feet carry 1.3 body weights at most
grip     the feet need a friction of 0.3 at most
balance  not judged, the footing never stays the same for 0.6 s
watch    nothing over the limits
```

## What each line measures

| Line | Measure | Names a time from |
| --- | --- | --- |
| slide | Distance a heel or ball point travels along the floor during one stretch within 4 mm of the level the feet stand on | 1 cm |
| dip | Depth a heel or ball point sinks below that level | 1 cm |
| pop | Distance of a joint from the cubic path through the two frames before it and the two after, where it stands out four times over the quarter second around it | 1 cm |
| fingers | Angle of a finger or thumb joint from its rest pose | 120° |
| follow | In 0.12–0.90 s, the palm turns at least 20° while the median world rotation of the five digit bases is at most 30% of that turn. Inspect the indicated interval, especially for intentional bracing. | A warning per affected hand |
| fall | Downward acceleration of the mass centre, read over a tenth of a second. Each flight is also fitted on its own frames | 1.3 g |
| load | Force on the feet in body weights | 5 |
| grip | Friction the feet need: sideways force over downward force, while they carry 0.8 body weights or more | 1.0 |
| balance | Distance of the pressure point from the sole points, while the contacts stay unchanged for 0.3 s before and after | 5 cm for 0.1 s |

The limits are the constants at the top of `movement/check.py`. `--out` writes the measurements as JSON in metres, seconds, degrees and g: the largest value of each line and a `found` list with `kind`, `at`, `value` and `text`.

## What it leaves out

- Only the floor counts as support. A clip that rests on a seat or a table reads as out of balance. The `props` line lists the objects the clip carries.
- Balance is judged while standing. A step or a gait is not judged for it.
- A leg is not judged for pops within a twentieth of a second of its own landing or push-off, where its path bends for real.
- A hand that stops on an object can show as a pop. The check does not know the object.
- The mass centre uses the fixed segment weights of `movement/support.py`. The pressure point leaves out turning momentum.

---

[Ajian Motion](../UPSTREAM.md)
