# Animazioni del Feral Pig: bestia, non soldato. Niente posa da fucile: gobbo, anche basse sulle gambe piegate,
# braccia lunghe che pendono in avanti con gli artigli a uncino, testa bassa e protesa, mandibola che si apre.
# Ogni tanto si aiuta con gli artigli: nel passo una mano tocca terra, nella corsa ogni due falcate balza
# piantando tutte e due le mani; la carica e' un galoppo a quattro zampe.
#
#   python Tools/ModelForge/vrepigh/feral_anims.py [clip ...]
#     -> Sandbox/GameData/Animations/Vrepighs/vrepighs_feral_pig/*.glb + animset.json (il gioco le usa solo per
#        il Feral Pig: le altre unita' Vrepigh restano con le clip della razza)
#
# Le pose si costruiscono nello spazio dello scheletro (Z in alto, -Y avanti, +X sinistra del personaggio): rotazioni
# attorno al giunto come in Engine/Renderer/ProceduralPose.h, piedi e mani messi con l'IK a due ossa, dita piegate
# verso il palmo. Le clip di movimento girano in tondo (l'ultimo fotogramma torna sul primo).
import sys, os, math, json
import bpy
from mathutils import Vector, Matrix, Quaternion

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '../../..'))
OUTDIR = os.path.join(ROOT, 'Sandbox/GameData/Animations/Vrepighs/vrepighs_feral_pig')
MODEL = os.path.join(ROOT, 'Sandbox/GameData/Models/Characters/vrepigh/variants/vrepighs_feral_pig.glb')
FPS = 30
PRE = 'mixamorig1:'
ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
ONLY = [a for a in ARGV if not a.startswith('--')]

bpy.ops.wm.read_factory_settings(use_empty=True)
SC = bpy.context.scene
SC.render.fps = FPS
bpy.ops.import_scene.gltf(filepath=MODEL)
ARM = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
for o in list(bpy.data.objects):
    if o is not ARM: bpy.data.objects.remove(o, do_unlink=True)
for a in list(bpy.data.actions): bpy.data.actions.remove(a)
bpy.context.view_layer.objects.active = ARM
ARM.select_set(True)
bpy.ops.object.mode_set(mode='POSE')
P = ARM.pose.bones
B = ARM.data.bones
for pb in P: pb.rotation_mode = 'QUATERNION'

REST = {n: B[n].matrix_local.copy() for n in P.keys()}
L = {n: B[n].length for n in P.keys()}
FWD = Vector((0, -1, 0)); UP = Vector((0, 0, 1)); LEFT = Vector((1, 0, 0))


def n_(b): return PRE + b
def upd(): bpy.context.view_layer.update()
def head(b): return P[n_(b)].head.copy()
def tail(b): return P[n_(b)].tail.copy()


def reset():
    for pb in P:
        pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0); pb.scale = (1, 1, 1)
    upd()


def rot(b, axis, deg):
    """rotazione nello spazio dello scheletro attorno al giunto dell'osso (i figli seguono)"""
    if abs(deg) < 1e-4: return
    rotq(b, Quaternion(Vector(axis).normalized(), math.radians(deg)))


def rotq(b, q):
    pb = P[n_(b)]; h = pb.head.copy()
    pb.matrix = Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h) @ pb.matrix
    upd()


def aim(b, d):
    pb = P[n_(b)]
    cur = (pb.tail - pb.head).normalized()
    rotq(b, cur.rotation_difference(Vector(d).normalized()))


def aim_at(b, point): aim(b, Vector(point) - head(b))


def two_bone(a, b, target, pole):
    """IK: l'osso a e l'osso b portano la punta di b sul bersaglio, il giunto in mezzo verso 'pole'"""
    root = head(a); la, lb = L[n_(a)], L[n_(b)]
    t = Vector(target) - root
    d = max(abs(la - lb) + 1e-3, min(t.length, la + lb - 1e-3))
    dirv = t.normalized()
    x = (la * la - lb * lb + d * d) / (2 * d)
    h = math.sqrt(max(0.0, la * la - x * x))
    pl = Vector(pole) - dirv * dirv.dot(Vector(pole))
    pl = pl.normalized() if pl.length > 1e-5 else FWD
    aim_at(a, root + dirv * x + pl * h)
    aim_at(b, root + dirv * d)


def palm(side):
    """normale del palmo adesso (in posa T i palmi guardano in basso)"""
    pb = P[n_(side + 'Hand')]
    R = pb.matrix.to_3x3() @ REST[n_(side + 'Hand')].to_3x3().inverted()
    return (R @ Vector((0, 0, -1))).normalized()


def claws(side, curl, spread=0.0):
    """dita piegate a uncino verso il palmo (curl 0 dritte, 1 artiglio, 1.6 pugno che graffia)"""
    pn = palm(side)
    for f, k in (('Index', 1.0), ('Middle', 1.0), ('Ring', 1.0), ('Pinky', 1.05), ('Thumb', 0.55)):
        for seg, base in ((1, 18), (2, 30), (3, 34)):
            bn = side + 'Hand' + f + str(seg)
            d = (tail(bn) - head(bn)).normalized()
            ax = d.cross(pn)
            if ax.length < 1e-4: continue
            rot(bn, ax, base * curl * k)
            if seg == 1 and spread and f != 'Thumb':
                s = {'Index': -1, 'Middle': -0.3, 'Ring': 0.4, 'Pinky': 1.0}[f]
                rot(bn, pn, spread * s * 9.0 * (1 if side == 'Left' else -1))


# ------------------------------------------------------------------ posa completa di un fotogramma
REST_ANKLE = {s: B[n_(s + 'Foot')].head_local.copy() for s in ('Left', 'Right')}
ANKLE_H = REST_ANKLE['Left'].z
SHOULDER = {s: B[n_(s + 'Arm')].head_local.copy() for s in ('Left', 'Right')}


def pose(p):
    """p: dizionario coi parametri del fotogramma (default sotto)"""
    q = dict(crouch=0.14, hunch=50.0, bend=0.0, twist=0.0, side_bend=0.0, hips_yaw=0.0, hips_roll=0.0, hips=(0, 0, 0),
             head_pitch=0.0, head_yaw=0.0, head_roll=0.0, jaw=6.0, ears=0.0, tail=(0.0, 0.0),
             feet=None, toe_lift=(0.0, 0.0), hands=None, hand_dir=None, curl=(1.0, 1.0), spread=(0.0, 0.0),
             elbow=(Vector((0.35, 0.8, -0.2)), Vector((-0.35, 0.8, -0.2))), shrug=(0.0, 0.0))
    q.update(p)
    reset()
    # anche: piu' basse (gambe piegate), un filo avanti, ruotate col passo
    hp = P[n_('Hips')]
    hp.matrix = Matrix.Translation(Vector(q['hips']) + Vector((0, -0.02, -q['crouch']))) @ hp.matrix; upd()
    rot('Hips', UP, q['hips_yaw']); rot('Hips', FWD, q['hips_roll'])
    rot('Hips', LEFT, q['hunch'] * 0.25)
    # schiena a gobba (la maggior parte in alto), testa che torna su a guardare avanti
    h = q['hunch'] + q['bend']
    rot('Spine', LEFT, h * 0.25); rot('Spine1', LEFT, h * 0.35); rot('Spine2', LEFT, h * 0.32)
    rot('Spine', FWD, q['side_bend'] * 0.5); rot('Spine1', FWD, q['side_bend'] * 0.5)
    rot('Spine1', UP, q['twist'] * 0.5); rot('Spine2', UP, q['twist'] * 0.5)
    for s, sh in zip(('Left', 'Right'), q['shrug']):
        rot(s + 'Shoulder', FWD, sh * (1 if s == 'Left' else -1))
        rot(s + 'Shoulder', LEFT, 10.0)                       # spalle in avanti
    tot = q['hunch'] * 1.25 + q['bend']
    rot('Neck', LEFT, -tot * 0.45 - q['head_pitch'] * 0.4)
    rot('Head', LEFT, -tot * 0.5 - q['head_pitch'] * 0.6 + 8.0)
    rot('Neck', UP, q['head_yaw'] * 0.4); rot('Head', UP, q['head_yaw'] * 0.6); rot('Head', FWD, q['head_roll'])
    rot('Jaw', LEFT, q['jaw'])
    for s, sg in (('Left', 1), ('Right', -1)):
        if n_(s + 'Ear') in P: rot(s + 'Ear', LEFT, -q['ears'] * 0.6); rot(s + 'Ear', UP, q['ears'] * sg * 0.4)
    if n_('Tail') in P:
        rot('Tail', UP, q['tail'][0]); rot('Tail', LEFT, q['tail'][1])
    # gambe: piedi dove dice il passo, ginocchia in avanti e un po' in fuori
    feet = q['feet'] or {s: REST_ANKLE[s] + Vector((0.025 * (1 if s == 'Left' else -1), -0.04 * (s == 'Left'), 0)) for s in ('Left', 'Right')}
    for s, sg in (('Left', 1), ('Right', -1)):
        a = Vector(feet[s])
        two_bone(s + 'UpLeg', s + 'Leg', a, Vector((0.25 * sg, -1.0, 0.1)))
        lift = q['toe_lift'][0 if s == 'Left' else 1]
        heading = Vector((0.08 * sg, -1.0, 0.0)).normalized()
        d = heading * 0.146 + Vector((0, 0, -0.1))
        if lift:
            d = Matrix.Rotation(math.radians(lift), 3, heading.cross(UP).normalized()) @ d
        aim(s + 'Foot', d)
        aim(s + 'ToeBase', Vector((heading.x, heading.y, min(0.0, -math.sin(math.radians(lift)) * 0.3))))
    # braccia: mani dove dice il movimento (penzoloni in avanti se non detto), gomiti indietro e in fuori
    for i, (s, sg) in enumerate((('Left', 1), ('Right', -1))):
        S = head(s + 'Arm')
        tgt = Vector(q['hands'][s]) if q['hands'] and q['hands'].get(s) is not None else S + Vector((0.07 * sg, -0.2, -0.5))
        two_bone(s + 'Arm', s + 'ForeArm', tgt, q['elbow'][i])
        hd = (q['hand_dir'] or {}).get(s)
        fa = (tail(s + 'ForeArm') - head(s + 'ForeArm')).normalized()
        aim(s + 'Hand', Vector(hd) if hd is not None else (fa + FWD * 0.35 + UP * -0.2))
        claws(s, q['curl'][i], q['spread'][i])


def key(frame):
    for pb in P:
        pb.keyframe_insert('rotation_quaternion', frame=frame)
        if pb.name == n_('Hips'): pb.keyframe_insert('location', frame=frame)


def smooth(x): x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)
def bell(t, a, b, c, d):
    """0 prima di a, sale fino a b, resta fino a c, scende fino a d"""
    if t <= a or t >= d: return 0.0
    if t < b: return smooth((t - a) / (b - a))
    if t <= c: return 1.0
    return 1.0 - smooth((t - c) / (d - c))
def lerp(a, b, t): return a * (1 - t) + b * t
def vlerp(a, b, t): return Vector(a) * (1 - t) + Vector(b) * t


# ------------------------------------------------------------------ passo
def gait(u, stride, lift, width=0.15, along=FWD):
    """piedi in un ciclo (u in radianti): appoggio da avanti a indietro, poi volo in alto e avanti"""
    feet, lifts = {}, []
    for s, sg, off in (('Left', 1, 0.0), ('Right', -1, math.pi)):
        v = (u + off) % (2 * math.pi)
        fw = stride / 2 * math.cos(v)
        up = lift * math.sin(v - math.pi) if v >= math.pi else 0.0
        base = Vector((REST_ANKLE[s].x * 0.6 + width * 0.4 * sg, REST_ANKLE[s].y, ANKLE_H))
        feet[s] = base + along * fw + UP * up
        # la caviglia si alza nella spinta, il piede arriva di tallone
        lifts.append(28.0 * math.sin(v - math.pi) if math.pi <= v < 1.45 * math.pi else (-10.0 * math.sin(v - math.pi) if v >= 1.45 * math.pi else 0.0))
    return feet, tuple(lifts)


def locomotion(name, frames, cycles, stride, lift, bob, crouch, hunch, arm_swing, along=FWD, claw_touch=None,
               bound=None, sway=4.0, hand_low=0.0, width=0.15, gallop=False, jaw=8.0):
    """clip di movimento in tondo: 'cycles' cicli di passo in 'frames' fotogrammi.
    claw_touch=(lato, t0, t1): la mano scende a toccare terra fra t0 e t1 (frazioni della clip).
    bound=(t0, t1): balzo con le due mani piantate davanti (corsa aiutata dagli artigli).
    gallop: a quattro zampe per tutta la clip"""
    act = bpy.data.actions.new('feral ' + name)
    ARM.animation_data_create(); ARM.animation_data.action = act
    for f in range(frames + 1):
        t = f / frames
        u = 2 * math.pi * cycles * t
        feet, lifts = gait(u, stride, lift, width, along)
        w4 = 1.0 if gallop else 0.0
        if bound: w4 = bell(t, bound[0], bound[0] + 0.12, bound[1] - 0.12, bound[1])
        touch = 0.0; tside = None
        if claw_touch:
            tside = claw_touch[0]; touch = bell(t, claw_touch[1], lerp(claw_touch[1], claw_touch[2], 0.4), lerp(claw_touch[1], claw_touch[2], 0.6), claw_touch[2])
        p = dict(crouch=crouch + bob * (0.5 - 0.5 * math.cos(2 * u)) + 0.06 * w4 + 0.06 * touch,
                 hunch=hunch + 3.0 * math.sin(2 * u) + 28.0 * w4 + 30.0 * touch,
                 hips_yaw=sway * math.sin(u) * (1 - w4), hips_roll=2.5 * math.cos(u) * (1 - w4),
                 twist=-sway * 1.4 * math.sin(u) * (1 - w4), head_pitch=4.0 * math.sin(2 * u) + 10.0 * w4,
                 jaw=jaw + 6.0 * w4 + 3.0 * math.sin(2 * u), ears=10.0 + 8.0 * w4,
                 tail=(10.0 * math.sin(u), 8.0 + 10.0 * w4), feet=feet, toe_lift=lifts, spread=(0.3, 0.3))
        # mani: penzolano basse in avanti e oscillano opposte alle gambe; nel balzo / galoppo battono a terra
        hands = {}
        for s, sg, off in (('Left', 1, math.pi), ('Right', -1, 0.0)):
            Sx = SHOULDER[s].x * 0.92
            hang = Vector((Sx + 0.02 * sg, SHOULDER[s].y - 0.33 - arm_swing * math.cos(u + off), 0.62 - hand_low - p['crouch'] * 0.8 + 0.05 * math.sin(u + off)))
            gph = (u * (2 if gallop else 1) + (0.0 if s == 'Left' else 0.5)) % (2 * math.pi)
            stroke = math.cos(gph)
            ground = Vector((Sx * 0.95, -0.55 - 0.22 * stroke, 0.04 + 0.12 * max(0.0, -math.sin(gph))))
            hp = vlerp(hang, ground, w4)
            if tside == s and touch > 0:
                hp = vlerp(hp, Vector((Sx * 1.05, -0.5, 0.03)), touch)
            hands[s] = hp
        p['hands'] = hands
        p['curl'] = (1.0 + 0.5 * (w4 + (touch if tside == 'Left' else 0)), 1.0 + 0.5 * (w4 + (touch if tside == 'Right' else 0)))
        pose(p)
        key(f + 1)
    act.frame_range = (1, frames + 1)
    return act


# ------------------------------------------------------------------ clip ferme e d'azione
def idle(name, frames, crouch=0.14, hunch=50.0):
    act = bpy.data.actions.new('feral ' + name)
    ARM.animation_data_create(); ARM.animation_data.action = act
    for f in range(frames + 1):
        t = f / frames; u = 2 * math.pi * t
        br = math.sin(u * 2)                                # respiro (due in un giro)
        look = math.sin(u) * 0.7 + 0.3 * math.sin(3 * u + 1)
        feet = {'Left': REST_ANKLE['Left'] + Vector((0.04, -0.07, 0)), 'Right': REST_ANKLE['Right'] + Vector((-0.03, 0.05, 0))}
        twitch = bell(t, 0.55, 0.6, 0.66, 0.72)             # gli artigli si stringono e si riaprono
        hands = {}
        for s, sg, ph in (('Left', 1, 0.0), ('Right', -1, 1.3)):
            hands[s] = Vector((SHOULDER[s].x * 0.95 + 0.03 * sg, SHOULDER[s].y - 0.3 - 0.03 * math.sin(u + ph), 0.6 - crouch * 0.8 + 0.02 * br))
        pose(dict(crouch=crouch + 0.008 * br, hunch=hunch + 2.5 * br, hips_yaw=3.0 * math.sin(u), hips_roll=1.5 * math.sin(u),
                  twist=-4.0 * math.sin(u), head_yaw=22.0 * look, head_pitch=-3.0 * br, head_roll=4.0 * math.sin(u * 3),
                  jaw=7.0 + 5.0 * max(0.0, br), ears=6.0 + 10.0 * bell(t, 0.2, 0.24, 0.3, 0.36), tail=(14.0 * math.sin(u * 2), 6.0),
                  feet=feet, shrug=(4.0 * br, 4.0 * br), curl=(1.0 + 0.5 * twitch, 1.0 + 0.3 * twitch), spread=(0.4, 0.4), hands=hands))
        key(f + 1)
    act.frame_range = (1, frames + 1)
    return act


def action(name, frames, fn):
    """clip d'azione: fn(t) -> parametri della posa"""
    act = bpy.data.actions.new('feral ' + name)
    ARM.animation_data_create(); ARM.animation_data.action = act
    for f in range(frames + 1):
        pose(fn(f / frames)); key(f + 1)
    act.frame_range = (1, frames + 1)
    return act


def S_(s): return SHOULDER[s]
STANCE = {'Left': REST_ANKLE['Left'] + Vector((0.04, -0.08, 0)), 'Right': REST_ANKLE['Right'] + Vector((-0.03, 0.06, 0))}
def hang(s, dz=0.0, dy=0.0):
    sg = 1 if s == 'Left' else -1
    return Vector((S_(s).x * 0.95 + 0.03 * sg, S_(s).y - 0.3 + dy, 0.48 + dz))


def melee_light(t):
    # zampata rapida della destra in diagonale: carica (0-0,3), colpo (0,3-0,55), ritorno
    k = smooth(t / 0.3) if t < 0.3 else (1 - 2 * smooth((t - 0.3) / 0.25) if t < 0.55 else -1 + smooth((t - 0.55) / 0.45))
    wind, hit = max(0, k), max(0, -k)
    R = hang('Right') * (1 - wind - hit) + Vector((-0.42, 0.05, 1.2)) * wind + Vector((0.12, -0.6, 0.55)) * hit
    return dict(feet=STANCE, twist=-25 * wind + 30 * hit, hunch=46 + 12 * hit, crouch=0.15 + 0.03 * hit, jaw=10 + 18 * hit,
                hands={'Left': hang('Left'), 'Right': R}, curl=(1.0, 0.7 + 0.8 * hit), spread=(0.3, 1.0 * wind),
                hand_dir={'Right': Vector((0.3, -0.6, -0.7)) if hit > 0.2 else None}, head_yaw=-8 * wind + 10 * hit)


def melee_normal(t):
    # rastrellata: prima la sinistra poi la destra, il busto che si gira a ogni colpo
    a = bell(t, 0.0, 0.18, 0.2, 0.42); b = bell(t, 0.3, 0.48, 0.5, 0.78)
    Lh = hang('Left') * (1 - a) + (Vector((0.4, 0.0, 1.15)) if t <= 0.18 else Vector((-0.1, -0.62, 0.55))) * a
    Rh = hang('Right') * (1 - b) + (Vector((-0.4, 0.0, 1.15)) if t <= 0.48 else Vector((0.1, -0.62, 0.55))) * b
    tw = (20 * a if t < 0.18 else -25 * a) + (-20 * b if t < 0.48 else 25 * b)
    return dict(feet=STANCE, twist=tw, hunch=48 + 10 * (a + b), crouch=0.15, jaw=10 + 16 * max(a, b),
                hands={'Left': Lh, 'Right': Rh}, curl=(0.8 + 0.6 * a, 0.8 + 0.6 * b), spread=(0.9 * a, 0.9 * b), head_yaw=tw * 0.3)


def melee_heavy(t):
    # balzo e calata a due zampe: si raccoglie, si alza con le braccia sopra la testa, si abbatte avanti
    load = bell(t, 0.0, 0.2, 0.25, 0.4); up = bell(t, 0.2, 0.38, 0.42, 0.55); slam = bell(t, 0.45, 0.55, 0.7, 1.0)
    feet = {s: STANCE[s] + Vector((0, -0.12 * slam, 0.04 * up)) for s in STANCE}
    hands = {}
    for s, sg in (('Left', 1), ('Right', -1)):
        hands[s] = hang(s) * (1 - up - slam) + Vector((0.22 * sg, 0.0, 1.75)) * up + Vector((0.16 * sg, -0.62, 0.15)) * slam
        if load > 0 and up == 0 and slam == 0: hands[s] = hang(s, dz=-0.05)
    return dict(feet=feet, hunch=50 + 10 * load - 50 * up + 35 * slam, crouch=0.14 + 0.07 * load - 0.1 * up + 0.05 * slam,
                jaw=8 + 30 * up + 20 * slam, head_pitch=-15 * up, hands=hands, curl=(0.6 + 0.9 * slam, 0.6 + 0.9 * slam),
                spread=(1.2 * up, 1.2 * up), ears=20 * up, tail=(0, 25 * up))


def parry(t):
    k = bell(t, 0.0, 0.15, 0.85, 1.0)
    hands = {'Left': hang('Left') * (1 - k) + Vector((-0.06, -0.42, 1.3)) * k, 'Right': hang('Right') * (1 - k) + Vector((0.06, -0.44, 1.26)) * k}
    return dict(feet=STANCE, crouch=0.14 + 0.05 * k, hunch=50 + 8 * k, head_pitch=10 * k, jaw=14 * k, hands=hands,
                hand_dir={'Left': Vector((-0.5, -0.4, 0.75)) if k > 0.3 else None, 'Right': Vector((0.5, -0.4, 0.75)) if k > 0.3 else None},
                curl=(1.3, 1.3), spread=(0.8 * k, 0.8 * k), ears=-10 * k)


def stunned(t):
    u = 2 * math.pi * t
    hands = {s: hang(s, dz=-0.08 + 0.04 * math.sin(u + i)) for i, s in enumerate(('Left', 'Right'))}
    feet = {'Left': STANCE['Left'] + Vector((0.02 * math.sin(u), 0, 0)), 'Right': STANCE['Right']}
    return dict(feet=feet, hunch=56 + 6 * math.sin(u), crouch=0.17, side_bend=10 * math.sin(u), head_roll=18 * math.sin(u * 2),
                head_yaw=15 * math.sin(u + 0.5), head_pitch=12, jaw=18, hands=hands, curl=(0.4, 0.4), ears=-20, tail=(0, -10))


def roar(t):
    # si alza sulle gambe, petto in fuori, braccia larghe con gli artigli aperti, muso al cielo e fauci spalancate
    k = bell(t, 0.0, 0.3, 0.8, 1.0); sh = math.sin(t * 60) * k * 0.6
    hands = {}
    for s, sg in (('Left', 1), ('Right', -1)):
        hands[s] = hang(s) * (1 - k) + Vector((0.62 * sg, -0.28, 1.15)) * k
    return dict(feet=STANCE, hunch=50 - 55 * k, crouch=0.14 - 0.08 * k, head_pitch=-28 * k + sh * 3, head_roll=sh * 4,
                jaw=6 + 34 * k, hands=hands, curl=(1.0 - 0.6 * k, 1.0 - 0.6 * k), spread=(1.5 * k, 1.5 * k), ears=28 * k,
                shrug=(14 * k, 14 * k), tail=(sh * 10, 28 * k),
                hand_dir={'Left': Vector((0.6, -0.3, 0.6)) if k > 0.3 else None, 'Right': Vector((-0.6, -0.3, 0.6)) if k > 0.3 else None})


def jump(t, back=False):
    load = bell(t, 0.0, 0.2, 0.22, 0.32); air = bell(t, 0.25, 0.4, 0.6, 0.78); land = bell(t, 0.7, 0.82, 0.86, 1.0)
    feet = {s: STANCE[s] + Vector((0, 0.08 * air * (-1 if back else 1), 0.2 * air)) for s in STANCE}
    hands = {}
    for s, sg in (('Left', 1), ('Right', -1)):
        reach = Vector((0.3 * sg, -0.55 if not back else -0.25, 1.05 if not back else 0.95))
        hands[s] = hang(s, dz=-0.1 * load - 0.15 * land) * (1 - air) + reach * air
    return dict(feet=feet, hips=(0, 0, 0.18 * air), crouch=0.14 + 0.1 * load + 0.1 * land - 0.05 * air,
                hunch=50 + 10 * load - 10 * air + 12 * land, jaw=8 + 22 * air, hands=hands,
                curl=(1.0 - 0.3 * air, 1.0 - 0.3 * air), spread=(air, air), tail=(0, 20 * air), ears=15 * air)


# ------------------------------------------------------------------ tutte le clip
CLIPS = {}
def make(key_, fn):
    if ONLY and key_ not in ONLY: return
    act = fn(); CLIPS[key_] = act
    print('clip', key_, int(act.frame_range[1] - 1), 'fotogrammi', flush=True)


make('idle', lambda: idle('idle', 90))
make('crouch_idle', lambda: idle('crouch idle', 90, crouch=0.22, hunch=62.0))
# passo: due cicli; al terzo passo la sinistra scende a toccare terra
make('walk', lambda: locomotion('walk', 56, 2, 0.5, 0.11, 0.025, 0.14, 48.0, 0.1, claw_touch=('Left', 0.52, 0.78)))
make('crouch_walk', lambda: locomotion('crouch walk', 60, 2, 0.4, 0.09, 0.02, 0.22, 60.0, 0.08, hand_low=0.1))
make('walk_back', lambda: locomotion('walk back', 56, 2, 0.4, 0.1, 0.02, 0.14, 48.0, 0.06, along=-FWD))
make('strafe_left', lambda: locomotion('strafe left', 40, 2, 0.32, 0.1, 0.02, 0.14, 48.0, 0.04, along=LEFT, sway=1.5, width=0.2))
make('strafe_right', lambda: locomotion('strafe right', 40, 2, 0.32, 0.1, 0.02, 0.14, 48.0, 0.04, along=-LEFT, sway=1.5, width=0.2))
# corsa: due falcate curve, poi un balzo con le due mani piantate davanti (in tondo)
make('run', lambda: locomotion('run', 34, 2, 0.95, 0.2, 0.05, 0.15, 56.0, 0.2, bound=(0.5, 0.98), sway=5.0, jaw=12.0))
make('charge', lambda: locomotion('charge', 18, 1, 1.0, 0.18, 0.05, 0.18, 52.0, 0.2, gallop=True, jaw=20.0))
make('jump_forward', lambda: action('jump forward', 30, lambda t: jump(t)))
make('jump_backward', lambda: action('jump backward', 30, lambda t: jump(t, True)))
make('melee_light', lambda: action('melee light', 18, melee_light))
make('melee_normal', lambda: action('melee normal', 24, melee_normal))
make('melee_heavy', lambda: action('melee heavy', 32, melee_heavy))
make('parry', lambda: action('parry', 18, parry))
make('stunned', lambda: action('stunned', 44, stunned))
make('roar', lambda: action('roar', 40, roar))

# ------------------------------------------------------------------ esporta (una clip per file, solo lo scheletro)
os.makedirs(OUTDIR, exist_ok=True)
bpy.ops.object.mode_set(mode='OBJECT')
FILE = {k: 'feral ' + k.replace('_', ' ') for k in CLIPS}
for a in bpy.data.actions: a.use_fake_user = True
for k, act in CLIPS.items():
    ARM.animation_data.action = act
    SC.frame_start, SC.frame_end = int(act.frame_range[0]), int(act.frame_range[1])
    for o in bpy.context.view_layer.objects: o.select_set(o is ARM)
    path = os.path.join(OUTDIR, FILE[k] + '.glb')
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True, export_animations=True,
                              export_animation_mode='ACTIVE_ACTIONS', export_force_sampling=True, export_frame_range=True,
                              export_yup=True, export_skins=True)
    print('esportata', path, flush=True)

if not ONLY:
    def F(k): return 'feral ' + k.replace('_', ' ')
    animset = {
        "_istruzioni": [
            "Animazioni del solo Feral Pig (unita' vrepighs_feral_pig), fatte da Tools/ModelForge/vrepigh/feral_anims.py sullo scheletro del Vrepigh.",
            "Una cartella col nome dell'unita' dentro quella della razza vale solo per quell'unita'; le clip che mancano si prendono dalla cartella della razza (fallback).",
            "Gobbo, mani basse con gli artigli a uncino, nessuna posa da fucile. Il passo ogni due cicli tocca terra con la sinistra, la corsa ogni due falcate balza sulle mani, la carica e' un galoppo a quattro zampe.",
            "style: la postura e' gia' nelle clip, quindi gobba e passo della razza qui sono spenti (restano respiro, sguardo, mandibola, orecchie e coda)."
        ],
        "fallback": "Vrepighs",
        "clips": {
            "aim_idle": F('idle'), "firing": F('idle'),
            "walk_start": F('walk'), "walk": F('walk'), "walk_stop": F('idle'),
            "walk_back_start": F('walk_back'), "walk_back": F('walk_back'), "walk_back_stop": F('idle'),
            "strafe_left": F('strafe_left'), "strafe_right": F('strafe_right'),
            "sprint": F('run'), "jump_forward": F('jump_forward'), "jump_backward": F('jump_backward'),
            "crouch_idle": F('crouch_idle'), "crouch_walk": F('crouch_walk'),
            "melee_light": F('melee_light'), "melee_normal": F('melee_normal'), "melee_heavy": F('melee_heavy'),
            "parry": F('parry'), "stunned": F('stunned'), "roar": F('roar'), "charge": F('charge')
        },
        "style": {
            "hunch": 0.0, "headUp": 0.0, "shoulderFwd": 0.0, "armOut": 0.0, "stance": 0.0, "knee": 0.0,
            "sway": 0.0, "swagger": 0.0, "bob": 0.0, "heavyStep": 0.0, "strideLen": 1.0, "rateMult": 1.0,
            "breath": 1.2, "breathRate": 0.4, "lookAmp": 20.0, "lookEvery": 1.6, "lookSpeed": 5.0, "aimSteady": 0.0,
            "chargeHunch": 0.0, "jaw": True, "jawIdle": 2.0, "ears": True, "tail": True
        }
    }
    json.dump(animset, open(os.path.join(OUTDIR, 'animset.json'), 'w'), indent=2, ensure_ascii=False)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'feral_anims.blend'))
print('fatto', len(CLIPS), 'clip', flush=True)
