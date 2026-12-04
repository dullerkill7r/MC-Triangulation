visual = "-■-■-"

print(f"{visual} MC Triangulaion tool {visual}")


## MATH HELPER FUNCTIONS

def toRad(degress):
    value = (degress + 180) % 360.0 - 180.0
    return value * (3.14286 / 180)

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
    string_pos = input(f"Position {id} Coordinates: ").strip()
    string_direction = input(f"Direction for {id}: ").strip()
    
    pos = format_string(string_pos)
    direction = toNumber(string_direction)
    
    return [pos, direction]

def main():
    A_data = ask("A")
    input(f"{visual} Move to B Coordinates {visual} [ PRESS:ENTER ]")
    B_data = ask("B")
    

    
    A_pos = A_data[0]
    A_dir = A_data[1]
        
    B_pos = B_data[0]
    B_dir = B_data[1]
    
    cord_array = triangulate( (A_pos["X"], A_pos["Y"]), A_dir, (B_pos["X"], B_pos["Y"]), B_dir )
    
    if cord_array:
        print(f"{visual} CALCULATED RESULT {visual}")
        print(f"X: {toNumber(cord_array[0])}, Z: {toNumber(cord_array[1])}")
        input("[ EXIT:ENTER ]")
    else:
        input(f"{visual} Triangulaion Failed [ EXIT:ENTER ] {visual}")
main()