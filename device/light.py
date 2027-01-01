"""Light state and colour calculations. Has no hardware dependencies."""

EFFECTS = ("solid", "breathe", "rainbow")
MA_PER_CHANNEL = 20  # one WS2812B colour channel at full brightness


def wheel(pos):
    """Map 0-255 to a colour around the rainbow."""
    pos %= 256
    if pos < 85:
        return (255 - pos * 3, pos * 3, 0)
    if pos < 170:
        pos -= 85
        return (0, 255 - pos * 3, pos * 3)
    pos -= 170
    return (pos * 3, 0, 255 - pos * 3)


def _check_int(name, value, high):
    if type(value) is not int or not 0 <= value <= high:
        raise ValueError("%s must be a whole number from 0 to %d" % (name, high))


class Light:
    def __init__(self, count, max_ma):
        self.count = count
        self.max_ma = max_ma
        self.state = {
            "on": True,
            "color": [255, 160, 60],
            "brightness": 50,
            "effect": "solid",
        }

    def update(self, changes):
        """Apply a partial update. Nothing changes if any value is invalid."""
        if not isinstance(changes, dict):
            raise ValueError("expected a JSON object")
        for key, value in changes.items():
            if key == "on":
                if type(value) is not bool:
                    raise ValueError("on must be true or false")
            elif key == "brightness":
                _check_int(key, value, 100)
            elif key == "effect":
                if value not in EFFECTS:
                    raise ValueError("effect must be one of: " + ", ".join(EFFECTS))
            elif key == "color":
                if not isinstance(value, list) or len(value) != 3:
                    raise ValueError("color must be [red, green, blue]")
                for channel in value:
                    _check_int("color", channel, 255)
            else:
                raise ValueError("unknown setting: %s" % key)
        self.state.update(changes)

    def frame(self, ms):
        """Return the (r, g, b) value of every LED at time ms."""
        s = self.state
        if not s["on"]:
            return [(0, 0, 0)] * self.count

        level = s["brightness"] / 100
        if s["effect"] == "rainbow":
            pixels = [
                wheel(i * 256 // self.count + ms // 20) for i in range(self.count)
            ]
        else:
            pixels = [tuple(s["color"])] * self.count
            if s["effect"] == "breathe":
                phase = (ms % 4000) / 2000  # 0..2, one breath every 4 s
                level *= 0.1 + 0.9 * (phase if phase < 1 else 2 - phase)

        # Dim everything if the strip would draw more than the supply allows.
        draw = sum(sum(p) for p in pixels) * level * MA_PER_CHANNEL / 255
        if draw > self.max_ma:
            level *= self.max_ma / draw
        return [tuple(int(c * level) for c in p) for p in pixels]
