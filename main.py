## IMPORTS

import os
import shutil
import time
import sys
import threading
import math

if sys.platform == "win32":
    import msvcrt
else:
    import select
    import termios
    import tty

##

## PANELPY

def _read_key(timeout=0.05):
    if sys.platform == "win32":
        if msvcrt.kbhit():
            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0"):
                if msvcrt.kbhit():
                    msvcrt.getwch()
                return None
            return ch
        time.sleep(timeout)
        return None

    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        ready, _, _ = select.select([fd], [], [], timeout)
        if ready:
            return sys.stdin.read(1)
        return None
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)

def _hex_to_fg(hex_color):
    if not isinstance(hex_color, str):
        return ""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return ""
    try:
        r = int(h[0:2], 16)
        g = int(h[2:4], 16)
        b = int(h[4:6], 16)
        return f"\033[38;2;{r};{g};{b}m"
    except ValueError:
        return ""
    
class _NodeHandle:
    def __init__(self, node):
        self._node = node

    def __getitem__(self, key):
        return self._node[key]

    def __setitem__(self, key, value):
        self._node[key] = value

    def edit(self, props):
        if not isinstance(props, dict):
            return self
        for k, v in props.items():
            if k in self._node and k not in {"id", "parent_id", "children", "_class"}:
                self._node[k] = v
        return self

class _Canvas:
    def __init__(self, width, height, default_fg=""):
        self.width = max(1, width)
        self.height = max(1, height)
        self.default_fg = default_fg
        self.chars = [[" " for _ in range(self.width)] for _ in range(self.height)]
        self.colors = [[default_fg for _ in range(self.width)] for _ in range(self.height)]

    def put(self, x, y, ch, fg=None):
        if 0 <= x < self.width and 0 <= y < self.height and ch:
            self.chars[y][x] = ch[0]
            if fg is not None:
                self.colors[y][x] = fg

    def write_text(self, x, y, text, max_w, fg=None):
        s = str(text)
        for i, ch in enumerate(s[:max(0, max_w)]):
            self.put(x + i, y, ch, fg)

    def draw_box(self, x, y, w, h, fg=None):
        if w <= 0 or h <= 0:
            return
        if w == 1 or h == 1:
            for yy in range(y, y + h):
                for xx in range(x, x + w):
                    self.put(xx, yy, "■", fg)
            return

        x2 = x + w - 1
        y2 = y + h - 1
        self.put(x, y, "┌", fg)
        self.put(x2, y, "┐", fg)
        self.put(x, y2, "└", fg)
        self.put(x2, y2, "┘", fg)

        for xx in range(x + 1, x2):
            self.put(xx, y, "─", fg)
            self.put(xx, y2, "─", fg)
        for yy in range(y + 1, y2):
            self.put(x, yy, "│", fg)
            self.put(x2, yy, "│", fg)

    def render_ansi(self):
        reset = "\033[0m"
        out_lines = []
        for y in range(self.height):
            row_parts = []
            active_fg = None
            for x in range(self.width):
                fg = self.colors[y][x]
                ch = self.chars[y][x]
                if fg != active_fg:
                    row_parts.append(fg if fg else reset)
                    active_fg = fg
                row_parts.append(ch)
            row_parts.append(reset)
            out_lines.append("".join(row_parts))
        return "\n".join(out_lines)


class _PanelPyRuntime:
    VALID_CLASSES = {"panel", "text", "label", "line", "array", "gap"}

    def _error(self, message):
        _color = "\033[91m"
        _reset = "\033[0m"
        _premsg = "[ PanelPy ]:"
        _vis = "╒════ "
        print(f"{_color}{_vis}{_premsg} {message}{_reset}")
        input(f"{_color}{_vis}{_premsg} PRESS 'ENTER/RETURN' TO EXIT{_reset}")
        sys.exit(1)

    def __init__(self):
        self.colors = {
            "Red": "#ff0000",
            "Green": "#00ff55",
            "Amber": "#ffaa00",
            "Cyan": "#00e5ff",
            "White": "#f0f0f0",
            "Purple": "#7700ff"
        }
        self.config = {
            "tick_rate": 10,
            "default_theme": self.colors["Green"],
        }
        self.env = {
            "nodes": {},
            "roots": [],
            "active_root_id": None,
            "counter": 0,
        }

    def setconfig(self, tick_rate, default_theme=None):
        self.config["tick_rate"] = max(1, int(tick_rate))
        if default_theme:
            self.config["default_theme"] = default_theme

    def _next_id(self):
        self.env["counter"] += 1
        return f"el_{self.env['counter']}"

    def _resolve_parent_id(self, parent):
        if parent is None:
            return None
        if isinstance(parent, str):
            return parent
        if isinstance(parent, dict) and "id" in parent:
            return parent["id"]
        return None

    def _anchor_offset(self, anchor, item_span, container_span):
        rem = max(0, container_span - item_span)
        if anchor == "center":
            return rem // 2
        if anchor == "right":
            return rem
        return 0

    def create(
        self,
        parent=None,
        _class=None,
        content=None,
        width=100,
        height=100,
        flow=False,
        anchor="left",
        center=False,
    ):
        el_class = _class
        if el_class not in self.VALID_CLASSES:
            return PanelPy._error(f"unsupported/unknown class/element type from '{str(el_class)}', check for mismatches") ##
        parent_id = self._resolve_parent_id(parent)
        node_id = self._next_id()
        node = {
            "id": node_id,
            "parent_id": parent_id,
            "children": [],
            "_class": el_class,
            "content": content,
            "width": max(0, min(100, float(width))),
            "height": max(0, min(100, float(height))),
            "flow": bool(flow),
            "anchor": anchor if anchor in {"left", "center", "right"} else "left",
            "center": bool(center),
        }

        self.env["nodes"][node_id] = node
        if parent_id and parent_id in self.env["nodes"]:
            self.env["nodes"][parent_id]["children"].append(node_id)
        else:
            self.env["roots"].append(node_id)

        return node

    def _render_node(self, canvas, node, box_x, box_y, box_w, box_h, parent_flow=False):
        if box_w <= 0 or box_h <= 0:
            return

        cls = node["_class"]
        content = node["content"]
        theme_hex = (
            content
            if isinstance(content, str) and content.startswith("#")
            else self.config["default_theme"]
        )
        fg = _hex_to_fg(theme_hex)

        if cls == "line":
            if not parent_flow:
                mid_y = box_y + (box_h // 2)
                for xx in range(box_x, box_x + box_w):
                    canvas.put(xx, mid_y, "═", fg)
            else:
                mid_x = box_x + (box_w // 2)
                for yy in range(box_y, box_y + box_h):
                    canvas.put(mid_x, yy, "║", fg)
            return

        if cls == "text":
            text_str = "" if content is None else str(content)
            lines = [
                text_str[i * box_w : (i + 1) * box_w]
                for i in range(box_h)
                if text_str[i * box_w : (i + 1) * box_w]
            ]
            start_y = box_y + (max(0, (box_h - len(lines)) // 2) if node["center"] else 0)
            for row_idx, chunk in enumerate(lines):
                tx = box_x + self._anchor_offset(node["anchor"], len(chunk), box_w)
                canvas.write_text(tx, start_y + row_idx, chunk, box_w, fg)
            return

        if cls == "label":
            canvas.draw_box(box_x, box_y, box_w, box_h, fg)
            inner_w = max(0, box_w - 2)
            inner_h = max(0, box_h - 2)
            if inner_w > 0 and inner_h > 0 and content is not None:
                text_str = str(content)
                lines = [
                    text_str[i * inner_w : (i + 1) * inner_w]
                    for i in range(inner_h)
                    if text_str[i * inner_w : (i + 1) * inner_w]
                ]
                start_y = box_y + 1 + (max(0, (inner_h - len(lines)) // 2) if node["center"] else 0)
                for row_idx, chunk in enumerate(lines):
                    tx = box_x + 1 + self._anchor_offset(node["anchor"], len(chunk), inner_w)
                    canvas.write_text(tx, start_y + row_idx, chunk, inner_w, fg)
            return

        if cls == "array":
            items = list(content) if isinstance(content, (list, tuple)) else []
            if not items:
                return
            # Reversed flow relative to vertical default:
            # vertical parent (flow=False) -> items flow left-to-right
            # horizontal parent (flow=True) -> items flow top-to-bottom
            reversed_horizontal = not parent_flow
            if reversed_horizontal:
                cell_w = max(3, box_w // len(items))
                total_w = min(box_w, cell_w * len(items))
                start_x = box_x + self._anchor_offset(node["anchor"], total_w, box_w)
                cur_x = start_x
                for item in items:
                    w_here = min(cell_w, box_x + box_w - cur_x)
                    if w_here < 2:
                        break
                    canvas.draw_box(cur_x, box_y, w_here, box_h, fg)
                    label_txt = str(item)[: max(0, w_here - 2)]
                    tx = cur_x + 1 + max(0, (w_here - 2 - len(label_txt)) // 2)
                    ty = box_y + (box_h // 2)
                    canvas.write_text(tx, ty, label_txt, max(0, w_here - 2), fg)
                    cur_x += w_here
            else:
                cell_h = max(3, box_h // len(items))
                ## PASTE PROVIDED STATEMENT
                cur_y = box_y
                for item in items:
                    h_here = min(cell_h, box_y + box_h - cur_y)
                    if h_here < 2:
                        break
                    canvas.draw_box(box_x, cur_y, box_w, h_here, fg)
                    label_txt = str(item)[: max(0, box_w - 2)]
                    tx = box_x + 1 + self._anchor_offset(node["anchor"], len(label_txt), max(0, box_w - 2))
                    ty = cur_y + (h_here // 2)
                    canvas.write_text(tx, ty, label_txt, max(0, box_w - 2), fg)
                    cur_y += h_here
            return

        if cls == "panel":
            canvas.draw_box(box_x, box_y, box_w, box_h, fg)
            inner_x = box_x + 1
            inner_y = box_y + 1
            inner_w = max(0, box_w - 2)
            inner_h = max(0, box_h - 2)

            if not node["flow"]:
                cursor_y = inner_y
                for child_id in node["children"]:
                    child = self.env["nodes"][child_id]
                    if child["_class"] == "line":
                        cw = inner_w
                        ch = max(1, min(inner_y + inner_h - cursor_y, int(round((child["height"] / 100.0) * inner_h)) or 1))
                        cx = inner_x
                    else:
                        cw = max(1, int(round((child["width"] / 100.0) * inner_w)))
                        ch = max(1, int(round((child["height"] / 100.0) * inner_h)))
                        cx = inner_x + self._anchor_offset(child["anchor"], cw, inner_w)

                    self._render_node(canvas, child, cx, cursor_y, cw, ch, parent_flow=False)
                    cursor_y += ch
                    if cursor_y >= inner_y + inner_h:
                        break
            else:
                cursor_x = inner_x
                for child_id in node["children"]:
                    child = self.env["nodes"][child_id]
                    if child["_class"] == "line":
                        cw = max(1, min(inner_x + inner_w - cursor_x, int(round((child["width"] / 100.0) * inner_w)) or 1))
                        ch = inner_h
                        cy = inner_y
                    else:
                        cw = max(1, int(round((child["width"] / 100.0) * inner_w)))
                        ch = max(1, int(round((child["height"] / 100.0) * inner_h)))
                        cy = inner_y + self._anchor_offset(child["anchor"], ch, inner_h)

                    self._render_node(canvas, child, cursor_x, cy, cw, ch, parent_flow=True)
                    cursor_x += cw
                    if cursor_x >= inner_x + inner_w:
                        break
        if cls == "gap":
            gap_len = max(0, int(content)) if content is not None else 0
            if gap_len <= 0:
                return

            # Since the canvas is already initialized with blank spaces (" "),
            # keeping this region untouched preserves an empty gap along the flow axis
            # (vertical rows when flow is False, horizontal columns when flow is True),
            # while any children placed inside this gap container still lay out cleanly.
            inner_x = box_x
            inner_y = box_y
            inner_w = max(0, box_w)
            inner_h = max(0, box_h)

            if not node["flow"]:
                cursor_y = inner_y
                for child_id in node["children"]:
                    child = self.env["nodes"][child_id]
                    if child["_class"] == "gap":
                        cw = inner_w
                        ch = max(0, int(child["content"])) if child["content"] is not None else 0
                        cx = inner_x + self._anchor_offset(child["anchor"], cw, inner_w)
                    elif child["_class"] == "line":
                        cw = inner_w
                        ch = max(1, min(inner_y + inner_h - cursor_y, int(round((child["height"] / 100.0) * inner_h)) or 1))
                        cx = inner_x
                    else:
                        cw = max(1, int(round((child["width"] / 100.0) * inner_w)))
                        ch = max(1, int(round((child["height"] / 100.0) * inner_h)))
                        cx = inner_x + self._anchor_offset(child["anchor"], cw, inner_w)

                    if ch > 0:
                        self._render_node(canvas, child, cx, cursor_y, cw, ch, parent_flow=False)
                        cursor_y += ch
                    if cursor_y >= inner_y + inner_h:
                        break
            else:
                cursor_x = inner_x
                for child_id in node["children"]:
                    child = self.env["nodes"][child_id]
                    if child["_class"] == "gap":
                        cw = max(0, int(child["content"])) if child["content"] is not None else 0
                        ch = inner_h
                        cy = inner_y + self._anchor_offset(child["anchor"], ch, inner_h)
                    elif child["_class"] == "line":
                        cw = max(1, min(inner_x + inner_w - cursor_x, int(round((child["width"] / 100.0) * inner_w)) or 1))
                        ch = inner_h
                        cy = inner_y
                    else:
                        cw = max(1, int(round((child["width"] / 100.0) * inner_w)))
                        ch = max(1, int(round((child["height"] / 100.0) * inner_h)))
                        cy = inner_y + self._anchor_offset(child["anchor"], ch, inner_h)

                    if cw > 0:
                        self._render_node(canvas, child, cursor_x, cy, cw, ch, parent_flow=True)
                        cursor_x += cw
                    if cursor_x >= inner_x + inner_w:
                        break
            return

    def enable(self, root):
        def _main(): 
            os.system("")
            root_id = self._resolve_parent_id(root)
            if root_id not in self.env["nodes"]:
                print("PanelPy: invalid root node passed to enable()")
                return False

            self.env["active_root_id"] = root_id
            delay = 1.0 / max(1, self.config["tick_rate"])
            last_size = None

            try:
                while True:
                    cols, rows = shutil.get_terminal_size(fallback=(80, 24))
                    # Leave 1 row margin so trailing newline doesn't scroll cmd
                    view_w = max(10, cols)
                    view_h = max(5, rows - 1)

                    if (view_w, view_h) != last_size:
                        sys_clear = "\033[2J\033[H"
                        print(sys_clear, end="", flush=True)
                        last_size = (view_w, view_h)

                    default_fg = _hex_to_fg(self.config["default_theme"])
                    canvas = _Canvas(view_w, view_h, default_fg=default_fg)

                    root_node = self.env["nodes"][root_id]
                    rw = max(1, int(round((root_node["width"] / 100.0) * view_w)))
                    rh = max(1, int(round((root_node["height"] / 100.0) * view_h)))
                    rx = self._anchor_offset(root_node["anchor"], rw, view_w)
                    ry = 0

                    self._render_node(canvas, root_node, rx, ry, rw, rh, parent_flow=False)
                    print("\033[H" + canvas.render_ansi(), end="", flush=True)
                    time.sleep(delay)
            except KeyboardInterrupt:
                print("\033[0m\nPanelPy stopped.")
        t = threading.Thread(target=_main, daemon=True)
        t.start()
    def edit(self,target=None, prop=None):
        if not target or not isinstance(prop, dict): return
        for key, val in prop.items():
            target[key] = val
    def capture(self, target=None, prop="content"):
        if target is None:
            return ""

        node = getattr(target, "_node", target)
        typed = ""
        cursor = "|"

        self.edit(target=target, prop={prop: f"{node.get(prop, '')}{cursor}"})

        while True:
            key = _read_key()
            if key is None:
                continue

            current = str(node.get(prop, ""))
            if current.endswith(cursor):
                current = current[:-len(cursor)]

            if key in ("\r", "\n"):
                self.edit(target=target, prop={prop: current})
                return typed.strip()

            if key in ("\x08", "\x7f"):  # Backspace
                if typed:
                    typed = typed[:-1]
                    if current:
                        current = current[:-1]
            elif key.isprintable():
                typed += key
                current += key

            self.edit(target=target, prop={prop: f"{current}{cursor}"})


PanelPy = _PanelPyRuntime()

##print(f"{visual} MC Triangulaion tool {visual}")

PanelPy.setconfig(10,PanelPy.colors["White"])
main_window = PanelPy.create(parent=None, _class="panel", width=100, height=100)
Title = PanelPy.create(parent=main_window, content="MC Triangulaion tool", _class="text", width=80, height=1, anchor="center")
PanelPy.create(parent=main_window, _class="line", height=1)

input_window = PanelPy.create(parent=main_window, _class="panel", width=98, height=60, anchor="center")
input_text = PanelPy.create(parent=input_window, content="", _class="text", width=80, height=80, anchor="center", center=True)

guide_window = PanelPy.create(parent=main_window, _class="panel", width=98, height=35, anchor="center")
guide_text = PanelPy.create(parent=guide_window, content="", _class="text", width=90, height=90, anchor="center", center=True)

PanelPy.enable(main_window)

## MATH HELPER FUNCTIONS

def toRad(degress):
    value = (degress + 180) % 360.0 - 180.0
    return value * (math.pi / 180)

def sin(x):
    term = x
    total = x
    for i in range(1,8):
        term *= -x * x / ((2 * i) * (2 * i + 1))
        total += term
    return total

def cos(x):
    term = 1.0
    total = 1.0
    for i in range(1,8):
        term *= -x * x / ((2 * i - 1) * (2 * i))
        total += term
    return total
##

## MAIN MATH FUNCTIONS

def sub_getvectors(pos1, dir1, pos2, dir2):
    x1, y1 = pos1
    dx1, dy1 = dir1
    x2, y2 = pos2
    dx2, dy2 = dir2
    
    cross_product = dx1 * dy2 - dy1 * dx2
    
    if abs(cross_product) < 1e-9:
        return False
    
    relativeX = x2 - x1
    relativeY = y2 - y1
    
    t = (relativeX * dy2 - relativeY * dx2) / cross_product
    u = (relativeX * dy1 - relativeY * dx1) / cross_product
    
    if t < 0 or u < 0:
        return False
    
    interceptX = x1 + t * dx1
    interceptY = y1 + t * dy1
    
    return [interceptX,interceptY]

def triangulate(A_pos, A_dir_deg, B_pos, B_dir_deg):
    A_dir = toRad(A_dir_deg)
    B_dir = toRad(B_dir_deg)

    directionA = (-sin(A_dir), cos(A_dir))
    directionB = (-sin(B_dir), cos(B_dir)) 
    
    return sub_getvectors(A_pos, directionA, B_pos, directionB)
##

def toNumber(v):
    return float(v)

def format_string(target):
    split = None
    if "," in target:
        split = target.split(",")
    else:
        split = target.split()
    
    X = toNumber(split[0])
    Y = None
    
    if len(split) > 2:
        Y = toNumber(split[2])
    else:
        Y = toNumber(split[1])
        
    return {"X":X, "Y":Y}

def ask(id):
    ##
    PanelPy.edit(target=guide_text, prop={
        "content": f"Enter the position coordinates for {id}, using the F3 menu"
    })
    PanelPy.edit(target=input_text, prop={
            "content": "Coordinates: "
    })
    
    string_pos = PanelPy.capture(target=input_text)
    ##
    
    ##
    
    PanelPy.edit(target=guide_text, prop={
            "content": f"Stay at the exact same coordinates and input the left and right direction for {id}, using the F3 menu"
    })
    PanelPy.edit(target=input_text, prop={
                "content": "direction: "
    })
    
    string_direction = PanelPy.capture(target=input_text)
    
    ##
    
    pos = format_string(string_pos)
    direction = toNumber(string_direction)
    
    return [pos, direction]

def main():
    A_data = ask("the first place")
    
    ##
        
    PanelPy.edit(target=guide_text, prop={
        "content": "Move a few hundred blocks sideways from the direction you captured, Once ready hit 'Enter/Return' inside this window"
    })
    PanelPy.edit(target=input_text, prop={
        "content": "Waiting for input"
    })
    
    input()
        
    ##
    
    B_data = ask("the second place")
    

    
    A_pos = A_data[0]
    A_dir = A_data[1]
        
    B_pos = B_data[0]
    B_dir = B_data[1]
    
    cord_array = triangulate( (A_pos["X"], A_pos["Y"]), A_dir, (B_pos["X"], B_pos["Y"]), B_dir )
    
    if cord_array:
        PanelPy.edit(target=input_text, prop={
                                "content": "CALCULATED RESULT"
        })
        PanelPy.edit(target=guide_text, prop={
                            "content": f"Position is at X: {int(cord_array[0])}, Z: {int(cord_array[1])}, hit 'Enter/Return' to close this window"
        })
        input()
    else:
        PanelPy.edit(target=guide_text, prop={
                    "content": "Hit 'Enter/Return' to close this window"
        })
        PanelPy.edit(target=input_text, prop={
                        "content": "Unable to triangulate"
        })
        input()
main()
