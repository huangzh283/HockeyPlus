// HOCKEY+ browser edition — perspective third-person Three.js renderer.
// Game rules stay in the 2D simulation; this module only presents its state.
import {
  WIDTH, HEIGHT, ARENA_LEFT, ARENA_TOP, ARENA_W, ARENA_H, ARENA_RIGHT, ARENA_BOTTOM,
  CENTER_X, CENTER_Y, BASE_GOAL_HALF, PUCK_R, PADDLE_R, BUFF_HALF,
  BUFF_NAMES, BUFF_COLORS, BUFF_BRIGHT, BUFF_DARK, BUFF_ANTIDOTE,
  BUFF_FAST, BUFF_TINI, BUFF_BIG, BUFF_FIELD, BUFF_DISARM, BUFF_LONG, BUFF_SLOW, BUFF_STICK,
  BUFF_BLINK_TIME, BUFF_BLINK_WARN, FIELD_OFFSET, FIELD_MARGIN, FOG_DURATION, EXPLODE_TOTAL, EXPLODE_CLOUD_TIME,
  PULSE_R, PULSE_BONUS, PULSE_TIME, LUNGE_TIME, paddleY, goalHalfWidth, antidoteActive, fieldActive,
  statePaddleRadius, isDisarmed, isSlowed, clamp,
} from './config.js';

const SKY_COLOR = 0x070d19;
const CAMERA_DISTANCE = 430;
const CAMERA_HEIGHT = 270;
const LOOK_AHEAD = 440;
const CAMERA_LERP = 0.14;

export class Renderer3D {
  constructor(gameCanvas) {
    this.gameCanvas = gameCanvas;
    this.three = null;
    this.scene = null;
    this.camera = null;
    this.renderer = null;
    this.webglCanvas = null;
    this.initPromise = null;
    try {
      this.renderMode = localStorage.getItem('hockeyplus-render') === '3d' ? '3d' : '2d';
    } catch (error) {
      this.renderMode = '2d';
    }
    this.toastText = '';
    this.toastUntil = 0;
    this.lastTime = performance.now();
    this.camX = CENTER_X;
    this.camY = CAMERA_HEIGHT;
    this.camZ = ARENA_BOTTOM + CAMERA_DISTANCE;
    this.lookX = CENTER_X;
    this.lookY = 0;
    this.lookZ = CENTER_Y;
    this.ufoMeshes = [];
    this.buffMeshes = [];
    this.debuffMeshes = [];
    this.pickupObjects = [];
    this.pickupTextures = new Map();
    this.pickupSignature = '';
    this.explosionPuffs = [];
    this.explosionGroup = null;
    this.explosionFlash = null;
    this.puckMesh = null;
    this.puckGlow = null;
    this.puckTouchDots = [];
    this.stickTether = null;
    this.stickHalo = null;
    this.effectPoints = null;
    this.effectGeometry = null;
    this.effectPositions = null;
    this.effectColors = null;
    this.effectCapacity = 600;
    this.fogClouds = [];
    this.fogTexture = null;
    this._failed = false;
    this.gameCanvas.style.backgroundColor = this.renderMode === '3d' ? 'transparent' : '#020308';
    this.gameCanvas.style.zIndex = this.renderMode === '3d' ? '2' : '';
  }

  async render(state, view, opts = {}) {
    if (this.renderMode !== '3d' || this._failed) return;
    try {
      if (!this.three) {
        if (!this.initPromise) {
          this.initPromise = import('../vendor/three.module.js').then((three) => {
            this.three = three;
            this._ensureRenderer();
            this._buildScene();
          });
        }
        await this.initPromise;
      }
      if (this.renderMode !== '3d') return;
      this._updateScene(state, opts, view);
      this.renderer.render(this.scene, this.camera);
      this.lastTime = performance.now();
    } catch (error) {
      console.warn('[3DRenderer] WebGL unavailable; returning to 2D.', error);
      this._failed = true;
      this.setRenderMode('2d');
      this.showToast('3D UNAVAILABLE — USING 2D');
    }
  }

  _ensureRenderer() {
    const THREE = this.three;
    this.webglCanvas = document.createElement('canvas');
    this.webglCanvas.id = 'game-3d';
    this.webglCanvas.width = WIDTH;
    this.webglCanvas.height = HEIGHT;
    Object.assign(this.webglCanvas.style, {
      position: 'absolute', left: '50%', top: '50%', transform: 'translate(-50%, -50%)',
      width: 'min(100vw, 177.7778dvh)', height: 'min(56.25vw, 100dvh)',
      display: 'none', zIndex: '1', pointerEvents: 'none',
    });
    const app = document.getElementById('app');
    (app || this.gameCanvas.parentElement).appendChild(this.webglCanvas);
    this.webglCanvas.style.display = this.renderMode === '3d' ? 'block' : 'none';
    this.renderer = new THREE.WebGLRenderer({
      canvas: this.webglCanvas, antialias: true, alpha: false, powerPreference: 'high-performance',
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
    this.renderer.setSize(WIDTH, HEIGHT, false);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.08;
  }

  _buildScene() {
    const THREE = this.three;
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(SKY_COLOR);
    this.scene.fog = new THREE.Fog(SKY_COLOR, 1150, 2300);
    this.camera = new THREE.PerspectiveCamera(48, WIDTH / HEIGHT, 1, 3000);

    this.scene.add(new THREE.HemisphereLight(0x9bcaff, 0x09101e, 1.55));
    const key = new THREE.DirectionalLight(0xffffff, 2.0);
    key.position.set(CENTER_X - 220, 520, CENTER_Y - 300);
    key.castShadow = true;
    key.shadow.mapSize.set(1024, 1024);
    key.shadow.camera.left = -500;
    key.shadow.camera.right = 500;
    key.shadow.camera.top = 600;
    key.shadow.camera.bottom = -600;
    this.scene.add(key);
    const blueFill = new THREE.PointLight(0x238bff, 900, 850);
    blueFill.position.set(ARENA_LEFT - 100, 190, CENTER_Y);
    this.scene.add(blueFill);
    const redFill = new THREE.PointLight(0xff3658, 900, 850);
    redFill.position.set(ARENA_RIGHT + 100, 190, CENTER_Y);
    this.scene.add(redFill);

    // Raised, rectangular rink table, with a visibly thick edge.
    const table = new THREE.Mesh(
      new THREE.BoxGeometry(ARENA_W + 36, 24, ARENA_H + 36),
      new THREE.MeshStandardMaterial({ color: 0x101a2b, metalness: 0.72, roughness: 0.32 }),
    );
    table.position.set(CENTER_X, -13, CENTER_Y);
    table.receiveShadow = true;
    table.castShadow = true;
    this.scene.add(table);

    const field = new THREE.Mesh(
      new THREE.BoxGeometry(ARENA_W, 3, ARENA_H),
      new THREE.MeshStandardMaterial({ color: 0x07111f, metalness: 0.36, roughness: 0.48, emissive: 0x061124 }),
    );
    field.position.set(CENTER_X, 1, CENTER_Y);
    field.receiveShadow = true;
    this.scene.add(field);

    const lineMat = new THREE.MeshBasicMaterial({ color: 0x245075, transparent: true, opacity: 0.62 });
    const redLineMat = new THREE.MeshBasicMaterial({ color: 0x7d263a, transparent: true, opacity: 0.74 });
    const blueLineMat = new THREE.MeshBasicMaterial({ color: 0x245891, transparent: true, opacity: 0.78 });
    const addLine = (x, z, w, d, mat = lineMat, y = 3.2) => {
      const line = new THREE.Mesh(new THREE.BoxGeometry(w, 0.8, d), mat);
      line.position.set(x, y, z);
      this.scene.add(line);
      return line;
    };
    // Fine floor grid and the hockey markings.
    for (let x = ARENA_LEFT + 48; x < ARENA_RIGHT; x += 84) addLine(x, CENTER_Y, 0.8, ARENA_H - 20, lineMat, 2.7);
    for (let z = ARENA_TOP + 48; z < ARENA_BOTTOM; z += 84) addLine(CENTER_X, z, ARENA_W - 20, 0.8, lineMat, 2.7);
    addLine(CENTER_X, CENTER_Y, ARENA_W - 12, 2.5, lineMat, 3.5);
    for (const [z, mat] of [[ARENA_TOP + 105, redLineMat], [ARENA_BOTTOM - 105, blueLineMat]]) {
      const ring = new THREE.Mesh(new THREE.TorusGeometry(118, 2.2, 8, 72), mat);
      ring.rotation.x = Math.PI / 2;
      ring.position.set(CENTER_X, 4, z);
      this.scene.add(ring);
      addLine(CENTER_X, z, 5, 5, mat, 4);
    }
    const centerRing = new THREE.Mesh(new THREE.TorusGeometry(74, 2.2, 8, 72), lineMat);
    centerRing.rotation.x = Math.PI / 2;
    centerRing.position.set(CENTER_X, 4, CENTER_Y);
    this.scene.add(centerRing);

    // Brushed-steel perimeter rails with color-coded inset seams and lit bolt heads.
    const railMat = new THREE.MeshStandardMaterial({ color: 0x7187a5, metalness: 0.62, roughness: 0.3, emissive: 0x182844 });
    const railCapMat = new THREE.MeshStandardMaterial({ color: 0xb7c9df, metalness: 0.72, roughness: 0.22, emissive: 0x1a2942 });
    const railH = 38;
    const accentMats = new Map();
    const accentMaterial = (color) => {
      if (!accentMats.has(color)) accentMats.set(color, new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.9 }));
      return accentMats.get(color);
    };
    const addRail = (x, z, w, d, accent = 0x3696ff, inward = 0) => {
      const rail = new THREE.Mesh(new THREE.BoxGeometry(w, railH, d), railMat);
      rail.position.set(x, railH / 2 + 3, z);
      rail.castShadow = true;
      rail.receiveShadow = true;
      this.scene.add(rail);
      const cap = new THREE.Mesh(new THREE.BoxGeometry(w + 3, 3, d + 3), railCapMat);
      cap.position.set(x, railH + 3, z);
      this.scene.add(cap);
      const strip = new THREE.Mesh(
        new THREE.BoxGeometry(d > w ? 1.4 : w - 12, 2.2, d > w ? d - 12 : 1.4),
        accentMaterial(accent),
      );
      if (d > w) strip.position.set(x + Math.sign(CENTER_X - x) * (w / 2 + 0.15), 24, z);
      else strip.position.set(x, 35, z + Math.sign(inward || (CENTER_Y - z)) * (d / 2 + 0.15));
      this.scene.add(strip);
      return { rail, cap, strip, x, z, w, d };
    };
    const goalHalf = BASE_GOAL_HALF + 8;
    const segment = (ARENA_W - goalHalf * 2) / 2;
    const topLeftRail = addRail(ARENA_LEFT + segment / 2, ARENA_TOP, segment, 16, 0xff3a5a, 1);
    const topRightRail = addRail(ARENA_RIGHT - segment / 2, ARENA_TOP, segment, 16, 0xff3a5a, 1);
    const bottomLeftRail = addRail(ARENA_LEFT + segment / 2, ARENA_BOTTOM, segment, 16, 0x3696ff, -1);
    const bottomRightRail = addRail(ARENA_RIGHT - segment / 2, ARENA_BOTTOM, segment, 16, 0x3696ff, -1);
    this.goalRailParts = [[topLeftRail, topRightRail], [bottomLeftRail, bottomRightRail]];
    this.goalRailBaseSegment = segment;
    addRail(ARENA_LEFT, CENTER_Y, 16, ARENA_H + 8, 0x3696ff);
    addRail(ARENA_RIGHT, CENTER_Y, 16, ARENA_H + 8, 0x3696ff);

    const boltDark = new THREE.MeshStandardMaterial({ color: 0x081329, metalness: 0.88, roughness: 0.2 });
    const boltSteel = new THREE.MeshStandardMaterial({ color: 0xb8cce6, metalness: 0.94, roughness: 0.15 });
    const boltBlue = new THREE.MeshStandardMaterial({ color: 0x1c8aff, emissive: 0x0d4caa, emissiveIntensity: 0.8, metalness: 0.4, roughness: 0.2 });
    const boltGeom = [
      new THREE.CylinderGeometry(5.5, 5.5, 2.8, 16),
      new THREE.CylinderGeometry(4.3, 4.3, 3.1, 16),
      new THREE.CylinderGeometry(2.6, 2.6, 3.4, 16),
    ];
    const addBolt = (x, y, z, side = 0) => {
      const bolt = new THREE.Group();
      const axisRotation = side ? Math.PI / 2 : 0;
      for (const [i, material] of [boltDark, boltSteel, boltBlue].entries()) {
        const head = new THREE.Mesh(boltGeom[i], material);
        head.rotation.z = axisRotation;
        head.position.x = side * (i * 0.2);
        bolt.add(head);
      }
      bolt.position.set(x, y, z);
      this.scene.add(bolt);
      return bolt;
    };
    for (let i = 0; i < 9; i++) {
      const z = ARENA_TOP + 34 + (ARENA_H - 68) * i / 8;
      addBolt(ARENA_LEFT + 7.5, 22, z, 1);
      addBolt(ARENA_RIGHT - 7.5, 22, z, 1);
    }
    this.goalRailBolts = [[], []];
    for (let team = 0; team < 2; team++) {
      const z = team === 0 ? ARENA_TOP : ARENA_BOTTOM;
      const innerZ = z + (team === 0 ? 8 : -8);
      for (const side of [-1, 1]) for (const fraction of [0.18, 0.5, 0.82]) {
        const x = side < 0 ? ARENA_LEFT + segment * fraction : ARENA_RIGHT - segment * fraction;
        const bolt = addBolt(x, railH + 4.7, innerZ, 0);
        this.goalRailBolts[team].push({ bolt, side, fraction });
      }
    }

    const postGeom = new THREE.CylinderGeometry(8, 8, railH + 10, 16);
    const postMat = new THREE.MeshStandardMaterial({ color: 0x46a8ff, metalness: 0.72, roughness: 0.24, emissive: 0x102e5c });
    this.goalPostMeshes = [[], []];
    for (let team = 0; team < 2; team++) {
      const z = team === 0 ? ARENA_TOP : ARENA_BOTTOM;
      for (const side of [-1, 1]) {
        const post = new THREE.Mesh(postGeom, postMat);
        post.position.set(CENTER_X + side * goalHalf, railH / 2 + 4, z);
        this.scene.add(post);
        this.goalPostMeshes[team].push({ mesh: post, side });
      }
    }

    const goalMat = [0xff3a5a, 0x3696ff].map((color) => new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.72 }));
    this.goalZoneMeshes = [];
    for (let team = 0; team < 2; team++) {
      const z = team === 0 ? ARENA_TOP + 8 : ARENA_BOTTOM - 8;
      const goal = new THREE.Mesh(new THREE.BoxGeometry(BASE_GOAL_HALF * 2, 2, 22), goalMat[team]);
      goal.position.set(CENTER_X, 4, z);
      this.scene.add(goal);
      this.goalZoneMeshes.push(goal);
    }

    // Lightweight goal cages sit outside each open goal mouth. The colored
    // frame and thin net grid remain visible from the behind-the-UFO camera.
    this.goalNetGroups = [];
    const addGoalNet = (team) => {
      const color = team === 0 ? 0xff3a5a : 0x3696ff;
      const frontZ = team === 0 ? ARENA_TOP : ARENA_BOTTOM;
      const direction = team === 0 ? -1 : 1;
      const backZ = frontZ + direction * 54;
      const left = -BASE_GOAL_HALF;
      const right = BASE_GOAL_HALF;
      const topY = 58;
      const group = new THREE.Group();
      group.position.x = CENTER_X;
      const netMat = new THREE.MeshBasicMaterial({ color: 0xb4c9e2, transparent: true, opacity: 0.38, depthWrite: false });
      const frameMat = new THREE.MeshStandardMaterial({ color, metalness: 0.56, roughness: 0.3, emissive: color, emissiveIntensity: 0.3 });
      const beam = (x, y, z, w, h, d, material) => {
        const part = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), material);
        part.position.set(x, y, z);
        group.add(part);
      };
      const midZ = (frontZ + backZ) / 2;
      for (const x of [left, right]) {
        beam(x, topY / 2, frontZ, 4, topY, 4, frameMat);
        beam(x, topY / 2, backZ, 3, topY, 3, frameMat);
        beam(x, topY / 2, midZ, 1.2, topY - 4, Math.abs(backZ - frontZ), netMat);
      }
      beam(0, topY, frontZ, right - left + 4, 4, 4, frameMat);
      beam(0, topY, backZ, right - left, 2, 2, frameMat);
      // Back mesh (vertical and horizontal cords).
      for (let x = left + 14; x < right; x += 14) beam(x, topY / 2, backZ, 0.8, topY - 3, 0.8, netMat);
      for (let y = 12; y < topY; y += 12) beam(0, y, backZ, right - left - 2, 0.8, 0.8, netMat);
      // Roof mesh makes the pocket read as a real net when seen from above.
      for (let x = left + 14; x < right; x += 14) beam(x, topY - 1, midZ, 0.8, 0.8, Math.abs(backZ - frontZ) - 2, netMat);
      for (let z = frontZ + direction * 14; direction < 0 ? z > backZ : z < backZ; z += direction * 14) {
        beam(0, topY - 1, z, right - left - 2, 0.8, 0.8, netMat);
      }
      // Side mesh cross-cords.
      for (let y = 12; y < topY; y += 12) {
        beam(left, y, midZ, 0.8, 0.8, Math.abs(backZ - frontZ), netMat);
        beam(right, y, midZ, 0.8, 0.8, Math.abs(backZ - frontZ), netMat);
      }
      this.scene.add(group);
      return group;
    };
    this.goalNetGroups.push(addGoalNet(0), addGoalNet(1));

    // FIELD's invisible physics gate is a transparent, animated-looking energy
    // shield at the real collision line, scaled along with LONG goals.
    this.fieldShieldGroups = [];
    const fieldShieldColors = [0xff3a5a, 0x3696ff];
    const fieldShieldHalf = BASE_GOAL_HALF + FIELD_MARGIN + PUCK_R;
    for (let team = 0; team < 2; team++) {
      const color = fieldShieldColors[team];
      const group = new THREE.Group();
      const panelMat = new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.13, side: THREE.DoubleSide, depthWrite: false });
      const panel = new THREE.Mesh(new THREE.BoxGeometry(fieldShieldHalf * 2, 48, 3), panelMat);
      group.add(panel);
      const lineMat = new THREE.MeshBasicMaterial({ color: team === 0 ? 0xff8294 : 0x8ed0ff, transparent: true, opacity: 0.86 });
      for (const y of [-24, 24]) {
        const line = new THREE.Mesh(new THREE.BoxGeometry(fieldShieldHalf * 2, 1.8, 4), lineMat);
        line.position.y = y;
        group.add(line);
      }
      for (const x of [-fieldShieldHalf, fieldShieldHalf]) {
        const post = new THREE.Mesh(new THREE.BoxGeometry(2, 48, 4), lineMat);
        post.position.x = x;
        group.add(post);
      }
      for (let i = -2; i <= 2; i++) {
        const node = new THREE.Mesh(new THREE.SphereGeometry(2.6, 10, 8), new THREE.MeshBasicMaterial({ color: 0xffffff }));
        node.position.set(i * fieldShieldHalf * 0.4, 0, 3);
        group.add(node);
      }
      group.position.set(CENTER_X, 28, team === 0 ? ARENA_TOP + FIELD_OFFSET : ARENA_BOTTOM - FIELD_OFFSET);
      group.visible = false;
      this.scene.add(group);
      this.fieldShieldGroups.push({ group, baseHalf: fieldShieldHalf });
    }

    const puckGroup = new THREE.Group();
    const puck = new THREE.Mesh(
      new THREE.SphereGeometry(PUCK_R, 40, 28),
      new THREE.MeshPhysicalMaterial({ color: 0xffdc3e, metalness: 0.2, roughness: 0.16, clearcoat: 0.95, clearcoatRoughness: 0.06, emissive: 0x805600, emissiveIntensity: 0.28 }),
    );
    puck.castShadow = true;
    puck.receiveShadow = true;
    puckGroup.add(puck);
    const puckSeamMat = new THREE.MeshStandardMaterial({ color: 0x8c5a14, metalness: 0.46, roughness: 0.28, emissive: 0x5c390c, emissiveIntensity: 0.25 });
    const meridian = new THREE.Mesh(new THREE.TorusGeometry(PUCK_R * 0.72, 0.75, 8, 40), puckSeamMat);
    puckGroup.add(meridian);
    const equator = new THREE.Mesh(new THREE.TorusGeometry(PUCK_R * 0.73, 0.55, 8, 40), new THREE.MeshStandardMaterial({ color: 0xfff0a3, metalness: 0.56, roughness: 0.22, emissive: 0x8a6820, emissiveIntensity: 0.24 }));
    equator.rotation.x = Math.PI / 2;
    puckGroup.add(equator);
    const puckSpec = new THREE.Mesh(new THREE.SphereGeometry(2.2, 12, 8), new THREE.MeshBasicMaterial({ color: 0xffffff }));
    puckSpec.position.set(-3.2, 4.2, 11.6);
    puckGroup.add(puckSpec);
    puckGroup.position.y = PUCK_R + 2.5;
    this.scene.add(puckGroup);
    this.puckMesh = puckGroup;
    const glow = new THREE.Mesh(
      new THREE.CircleGeometry(PUCK_R * 2.1, 32),
      new THREE.MeshBasicMaterial({ color: 0xffdb46, transparent: true, opacity: 0.3, side: THREE.DoubleSide }),
    );
    glow.rotation.x = -Math.PI / 2;
    glow.position.y = 3.5;
    this.scene.add(glow);
    this.puckGlow = glow;

    // Contact-color arc, sticky tether, and the same sparks/trail used by 2D.
    const touchMat = new THREE.MeshBasicMaterial({ color: 0x3696ff });
    const touchDotGeom = new THREE.SphereGeometry(1.7, 8, 6);
    for (let i = 0; i < 9; i++) {
      const dot = new THREE.Mesh(touchDotGeom, touchMat);
      dot.visible = false;
      this.scene.add(dot);
      this.puckTouchDots.push(dot);
    }
    this.puckTouchMat = touchMat;
    this.stickHalo = new THREE.Mesh(
      new THREE.TorusGeometry(PUCK_R + 5, 1.4, 8, 36),
      new THREE.MeshBasicMaterial({ color: BUFF_COLORS[BUFF_STICK], transparent: true, opacity: 0.9, side: THREE.DoubleSide }),
    );
    this.stickHalo.rotation.x = Math.PI / 2;
    this.stickHalo.visible = false;
    this.scene.add(this.stickHalo);
    const tetherGeometry = new THREE.BufferGeometry();
    tetherGeometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(6), 3));
    const tetherMaterial = new THREE.LineDashedMaterial({ color: BUFF_BRIGHT[BUFF_STICK], dashSize: 10, gapSize: 7, linewidth: 2, transparent: true, opacity: 0.95, depthWrite: false });
    this.stickTether = new THREE.Line(tetherGeometry, tetherMaterial);
    this.stickTether.visible = false;
    this.stickTether.renderOrder = 7;
    this.scene.add(this.stickTether);

    this.effectGeometry = new THREE.BufferGeometry();
    this.effectPositions = new Float32Array(this.effectCapacity * 3);
    this.effectColors = new Float32Array(this.effectCapacity * 3);
    const effectPositionAttr = new THREE.BufferAttribute(this.effectPositions, 3).setUsage(THREE.DynamicDrawUsage);
    const effectColorAttr = new THREE.BufferAttribute(this.effectColors, 3).setUsage(THREE.DynamicDrawUsage);
    this.effectGeometry.setAttribute('position', effectPositionAttr);
    this.effectGeometry.setAttribute('color', effectColorAttr);
    this.effectGeometry.setDrawRange(0, 0);
    this.effectPoints = new THREE.Points(this.effectGeometry, new THREE.PointsMaterial({ size: 12, sizeAttenuation: true, vertexColors: true, transparent: true, opacity: 0.9, depthWrite: false, toneMapped: false }));
    this.effectPoints.renderOrder = 6;
    this.scene.add(this.effectPoints);

    const bodyGeom = new THREE.LatheGeometry([
      new THREE.Vector2(0, 4),
      new THREE.Vector2(PADDLE_R * 0.42, 4),
      new THREE.Vector2(PADDLE_R * 0.78, 5.5),
      new THREE.Vector2(PADDLE_R, 9),
      new THREE.Vector2(PADDLE_R * 0.94, 11.5),
      new THREE.Vector2(PADDLE_R * 0.72, 14),
      new THREE.Vector2(PADDLE_R * 0.48, 16),
      new THREE.Vector2(0, 16.5),
    ], 48);
    const rimGeom = new THREE.TorusGeometry(PADDLE_R * 0.90, 3.8, 10, 56);
    const trimGeom = new THREE.TorusGeometry(PADDLE_R * 0.70, 1.4, 8, 56);
    const chargeRingGeom = new THREE.TorusGeometry(PADDLE_R + 11, 1.5, 8, 64);
    const chargeDotGeom = new THREE.SphereGeometry(2.5, 8, 6);
    const buffRingGeom = new THREE.TorusGeometry(PADDLE_R + 22, 2.2, 8, 64);
    const pulseRingGeom = new THREE.TorusGeometry(1, 0.025, 8, 64);
    this.ufoMeshes = [];
    this.ufoVisuals = [];
    for (let team = 0; team < 2; team++) {
      const color = team === 0 ? 0xff304f : 0x278eff;
      const group = new THREE.Group();
      const bodyMat = new THREE.MeshStandardMaterial({ color, metalness: 0.66, roughness: 0.25, emissive: color, emissiveIntensity: 0.22 });
      const rimMat = new THREE.MeshStandardMaterial({ color: 0xb9dcff, metalness: 0.94, roughness: 0.15, emissive: color, emissiveIntensity: 0.4 });
      const trimMat = new THREE.MeshStandardMaterial({ color: team === 0 ? 0xff8294 : 0x8ed0ff, metalness: 0.82, roughness: 0.18, emissive: color, emissiveIntensity: 0.7 });
      const domeMat = new THREE.MeshPhysicalMaterial({ color: 0xe7f5ff, metalness: 0.12, roughness: 0.11, clearcoat: 1, clearcoatRoughness: 0.06, emissive: color, emissiveIntensity: 0.16 });
      const body = new THREE.Mesh(bodyGeom, bodyMat);
      body.castShadow = true;
      body.receiveShadow = true;
      const rim = new THREE.Mesh(rimGeom, rimMat);
      rim.rotation.x = Math.PI / 2;
      rim.position.y = 9;
      const trim = new THREE.Mesh(trimGeom, trimMat);
      trim.rotation.x = Math.PI / 2;
      trim.position.y = 16.2;
      const dome = new THREE.Mesh(new THREE.SphereGeometry(PADDLE_R * 0.43, 32, 20, 0, Math.PI * 2, 0, Math.PI / 2), domeMat);
      dome.position.y = 18;
      const glassGlint = new THREE.Mesh(new THREE.SphereGeometry(2.1, 12, 8), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.7 }));
      glassGlint.scale.set(1.7, 0.35, 0.65);
      glassGlint.position.set(-4, 27, 4);
      group.add(body, rim, trim, dome, glassGlint);

      // Directional nose lights and rear engines make the saucer read from
      // behind as a vehicle, while the rotating rim lamps retain its UFO feel.
      const noseMat = new THREE.MeshBasicMaterial({ color: team === 0 ? 0xffc0c8 : 0xb8e4ff });
      const noseLamp = new THREE.Mesh(new THREE.ConeGeometry(4.2, 9, 10), noseMat);
      noseLamp.rotation.x = Math.PI / 2;
      noseLamp.position.set(0, 14, PADDLE_R * 0.96);
      group.add(noseLamp);
      const engineMat = new THREE.MeshBasicMaterial({ color: team === 0 ? 0xff4a62 : 0x48aaff, transparent: true, opacity: 0.78 });
      const engineGeom = new THREE.SphereGeometry(3.2, 12, 8);
      for (const x of [-10, 10]) {
        const engine = new THREE.Mesh(engineGeom, engineMat);
        engine.scale.set(1, 0.55, 1.4);
        engine.position.set(x, 6, -PADDLE_R * 0.74);
        group.add(engine);
      }
      const lampMats = [
        new THREE.MeshBasicMaterial({ color: 0xffe27a }),
        new THREE.MeshBasicMaterial({ color: team === 0 ? 0xff8294 : 0x8ed0ff }),
      ];
      const lampGroup = new THREE.Group();
      const lampGeom = new THREE.SphereGeometry(2.2, 10, 8);
      for (let i = 0; i < 7; i++) {
        const angle = -Math.PI / 2 + i * Math.PI * 2 / 7;
        const lamp = new THREE.Mesh(lampGeom, lampMats[i % 2]);
        lamp.position.set(Math.cos(angle) * PADDLE_R * 0.87, 9.5, Math.sin(angle) * PADDLE_R * 0.87);
        lampGroup.add(lamp);
      }
      group.add(lampGroup);
      const fastStreakMat = new THREE.MeshBasicMaterial({ color: BUFF_COLORS[BUFF_FAST], transparent: true, opacity: 0.62, depthWrite: false });
      const fastStreaks = [];
      const fastStreakGeom = new THREE.BoxGeometry(2.2, 1.2, 22);
      for (let i = 0; i < 6; i++) {
        const streak = new THREE.Mesh(fastStreakGeom, fastStreakMat);
        streak.position.set((i % 3 - 1) * 13, 9 + Math.floor(i / 3) * 7, -PADDLE_R - 14 - (i % 3) * 5);
        streak.visible = false;
        group.add(streak);
        fastStreaks.push(streak);
      }

      // Segmented pulse-charge ring: it fills around the saucer and turns gold
      // at full charge, matching the 2D charge arc without rebuilding geometry.
      const chargeRingMat = new THREE.MeshBasicMaterial({ color: 0x293653, transparent: true, opacity: 0.7 });
      const chargeRing = new THREE.Mesh(chargeRingGeom, chargeRingMat);
      chargeRing.rotation.x = Math.PI / 2;
      chargeRing.position.y = 4;
      chargeRing.visible = false;
      group.add(chargeRing);
      const chargeMat = new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.8, roughness: 0.2 });
      const chargeDots = [];
      for (let i = 0; i < 36; i++) {
        const angle = -Math.PI / 2 + i * Math.PI * 2 / 36;
        const dot = new THREE.Mesh(chargeDotGeom, chargeMat);
        dot.position.set(Math.cos(angle) * (PADDLE_R + 11), 4, Math.sin(angle) * (PADDLE_R + 11));
        dot.visible = false;
        group.add(dot);
        chargeDots.push(dot);
      }

      const buffMat = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xffffff, emissiveIntensity: 0.6, transparent: true, opacity: 0.9 });
      const buffRing = new THREE.Mesh(buffRingGeom, buffMat);
      buffRing.rotation.x = Math.PI / 2;
      buffRing.position.y = 3.5;
      buffRing.visible = false;
      group.add(buffRing);
      const storedMat = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xffffff, emissiveIntensity: 0.5, metalness: 0.32, roughness: 0.3 });
      const storedBadge = new THREE.Mesh(new THREE.BoxGeometry(15, 8, 15), storedMat);
      storedBadge.position.set(PADDLE_R + 21, 21, 0);
      storedBadge.visible = false;
      group.add(storedBadge);
      const storedIconMat = new THREE.MeshBasicMaterial({ map: this._getPickupTexture(BUFF_ANTIDOTE), transparent: true, side: THREE.DoubleSide, toneMapped: false });
      const storedIcon = new THREE.Mesh(new THREE.PlaneGeometry(14, 14), storedIconMat);
      storedIcon.rotation.x = -Math.PI / 2;
      storedIcon.position.set(PADDLE_R + 21, 25.2, 0);
      storedIcon.visible = false;
      group.add(storedIcon);
      const activeTagMat = new THREE.SpriteMaterial({ transparent: true, depthWrite: false, toneMapped: false });
      const activeTagSprite = new THREE.Sprite(activeTagMat);
      activeTagSprite.position.set(0, 68, 0);
      activeTagSprite.scale.set(122, 38, 1);
      activeTagSprite.visible = false;
      activeTagSprite.renderOrder = 8;
      group.add(activeTagSprite);
      const storedTagMat = new THREE.SpriteMaterial({ transparent: true, depthWrite: false, toneMapped: false });
      const storedTagSprite = new THREE.Sprite(storedTagMat);
      storedTagSprite.position.set(PADDLE_R + 25, 43, 0);
      storedTagSprite.scale.set(108, 34, 1);
      storedTagSprite.visible = false;
      storedTagSprite.renderOrder = 8;
      group.add(storedTagSprite);
      const pulseMat = new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0, side: THREE.DoubleSide, depthWrite: false });
      const pulseRing = new THREE.Mesh(pulseRingGeom, pulseMat);
      pulseRing.rotation.x = Math.PI / 2;
      pulseRing.position.y = 5;
      pulseRing.visible = false;
      group.add(pulseRing);

      this.scene.add(group);
      this.ufoMeshes.push(group);
      this.ufoVisuals.push({ group, bodyMat, rimMat, trimMat, domeMat, lampMats, lampGroup, noseMat, engineMat, fastStreaks, fastStreakMat, chargeRing, chargeRingMat, chargeDots, chargeMat, buffRing, buffMat, storedBadge, storedMat, storedIcon, storedIconMat, activeTagMat, activeTagSprite, activeTagKey: '', activeTagTexture: null, storedTagMat, storedTagSprite, storedTagKey: '', storedTagTexture: null, pulseRing, pulseMat });
    }

    // Soft, drifting fog banks use layered radial sprites at several heights,
    // rather than a flat translucent rectangle over the rink.
    const fogCanvas = document.createElement('canvas');
    fogCanvas.width = 128;
    fogCanvas.height = 128;
    const fogCtx = fogCanvas.getContext('2d');
    for (const [x, y, radius, alpha] of [[58, 60, 63, 0.42], [86, 47, 42, 0.20], [40, 88, 38, 0.18]]) {
      const gradient = fogCtx.createRadialGradient(x, y, 2, x, y, radius);
      gradient.addColorStop(0, `rgba(170,186,205,${alpha})`);
      gradient.addColorStop(0.52, `rgba(110,130,157,${alpha * 0.62})`);
      gradient.addColorStop(1, 'rgba(63,78,101,0)');
      fogCtx.fillStyle = gradient;
      fogCtx.fillRect(0, 0, 128, 128);
    }
    this.fogTexture = new THREE.CanvasTexture(fogCanvas);
    this.fogTexture.colorSpace = THREE.SRGBColorSpace;
    this.fogClouds = [];
    for (let i = 0; i < 22; i++) {
      const phase = i * 1.73;
      const baseX = ARENA_LEFT + ((i * 137) % ARENA_W);
      const baseZ = ARENA_TOP + ((i * 193) % ARENA_H);
      const width = 145 + (i % 5) * 24;
      const height = 72 + (i % 4) * 18;
      const material = new THREE.SpriteMaterial({ map: this.fogTexture, color: 0x91a3bb, transparent: true, opacity: 0, depthWrite: false });
      const cloud = new THREE.Sprite(material);
      cloud.position.set(baseX, 15 + (i % 4) * 15, baseZ);
      cloud.scale.set(width, height, 1);
      cloud.renderOrder = 4;
      this.scene.add(cloud);
      this.fogClouds.push({ sprite: cloud, baseX, baseZ, phase, width, height });
    }

    // A real burst of layered smoke, not a single black ball. The dark core
    // hides the charred saucer briefly; expanding gray puffs then dissipate.
    this.explosionGroup = new THREE.Group();
    this.explosionGroup.visible = false;
    this.explosionPuffs = [];
    const smokeGeom = new THREE.SphereGeometry(1, 12, 10);
    for (let i = 0; i < 43; i++) {
      const core = i < 5;
      const n = core ? i : i - 5;
      const layer = core ? -1 : (n < 16 ? 0 : 1);
      const idx = core ? i : (layer === 0 ? n : n - 16);
      const f1 = ((idx * 37 + Math.max(0, layer) * 19) % 100) / 100;
      const f2 = ((idx * 53 + Math.max(0, layer) * 11) % 100) / 100;
      const tone = core ? 92 + i * 9 : Math.round((layer === 0 ? 82 : 126) + 50 * f1);
      const angle = idx * 2.399963 + Math.max(0, layer) * 0.7;
      const distance = core ? 5 + idx * 2 : (18 + 46 * f1) * 1.4;
      const radius = core ? 27 + idx * 1.8 : (14 + 20 * f2) * (layer === 0 ? 1 : 0.78);
      const alpha = core ? 0.92 : (layer === 0 ? 0.82 : 0.68);
      const material = new THREE.MeshBasicMaterial({ color: new THREE.Color(tone / 255, tone / 255, Math.min(1, (tone + 6) / 255)), transparent: true, opacity: 0, depthWrite: false });
      const puff = new THREE.Mesh(smokeGeom, material);
      this.explosionGroup.add(puff);
      this.explosionPuffs.push({ mesh: puff, angle, distance, radius, alpha, core, layer });
    }
    this.scene.add(this.explosionGroup);
    const flashMat = new THREE.MeshBasicMaterial({ color: 0xffd27a, transparent: true, opacity: 0, side: THREE.DoubleSide, depthWrite: false });
    this.explosionFlash = new THREE.Mesh(new THREE.TorusGeometry(1, 0.035, 8, 64), flashMat);
    this.explosionFlash.rotation.x = Math.PI / 2;
    this.explosionFlash.visible = false;
    this.scene.add(this.explosionFlash);
  }

  _updateScene(state, opts, view) {
    const pads = state.pads || [];
    const puck = state.puck || [CENTER_X, CENTER_Y];
    const now = performance.now();
    const frameDt = clamp((now - this.lastTime) / 1000, 0, 0.05);
    if (this.puckMesh) {
      this.puckMesh.position.set(puck[0], PUCK_R + 2.5 + Math.sin(now * 0.008) * 0.35, puck[1]);
      this.puckMesh.rotation.x += (Number(puck[3]) || 0) / PUCK_R * frameDt;
      this.puckMesh.rotation.z -= (Number(puck[2]) || 0) / PUCK_R * frameDt;
    }
    if (this.puckGlow) this.puckGlow.position.set(puck[0], 3.5, puck[1]);

    const activeBuffs = state.buffs_active || [];
    for (let team = 0; team < 2; team++) {
      const pad = pads[team] || [];
      const x = Number.isFinite(pad[0]) ? pad[0] : (team === 0 ? CENTER_X - 132 : CENTER_X + 132);
      // Snapshot slots 2 and 3 are lunge time/power; slot 1 is charge, not Y.
      const lungeT = Number(pad[2]) || 0;
      const z = paddleY(team, lungeT, Number(pad[3]) || 0);
      const ufo = this.ufoMeshes[team];
      const visual = this.ufoVisuals[team];
      const radiusScale = statePaddleRadius(state, team) / PADDLE_R;
      const charge = clamp(Number(pad[1]) || 0, 0, 1);
      const fullCharge = charge >= 0.995;
      const blackened = !!(state.black_ufo && state.black_ufo[team]);
      if (ufo && visual) {
        const lungeProgress = lungeT > 0 ? clamp(1 - lungeT / LUNGE_TIME, 0, 1) : 0;
        const bounce = Math.sin(Math.PI * lungeProgress) * 8;
        ufo.position.set(x, Math.sin(now * 0.003 + team) * 2 + bounce, z);
        ufo.rotation.y = team === 0 ? 0 : Math.PI;
        ufo.rotation.z = Math.sin(now * 0.0014 + team) * 0.045;
        ufo.scale.setScalar(radiusScale);
        visual.lampGroup.rotation.y = now * 0.00055;

        visual.bodyMat.color.setHex(blackened ? 0x24242c : (team === 0 ? 0xff304f : 0x278eff));
        visual.bodyMat.emissive.setHex(blackened ? 0x08080a : (team === 0 ? 0xff304f : 0x278eff));
        visual.rimMat.color.setHex(blackened ? 0x555562 : 0xb9dcff);
        visual.rimMat.emissive.setHex(blackened ? 0x120c10 : (team === 0 ? 0xff304f : 0x278eff));
        visual.trimMat.color.setHex(blackened ? 0x524449 : (team === 0 ? 0xff8294 : 0x8ed0ff));
        visual.trimMat.emissive.setHex(blackened ? 0x10090c : (team === 0 ? 0xff304f : 0x278eff));
        visual.noseMat.color.setHex(blackened ? 0x4c3b42 : (team === 0 ? 0xffc0c8 : 0xb8e4ff));
        visual.engineMat.color.setHex(blackened ? 0x302a31 : (team === 0 ? 0xff4a62 : 0x48aaff));
        visual.engineMat.opacity = blackened ? 0.3 : 0.78;
        visual.domeMat.color.setHex(blackened ? 0x555562 : 0xe7f5ff);
        visual.domeMat.emissive.setHex(blackened ? 0x09090d : (team === 0 ? 0xff304f : 0x278eff));
        visual.lampMats[0].color.setHex(blackened ? 0x5d4930 : 0xffe27a);
        visual.lampMats[1].color.setHex(blackened ? 0x3c3039 : (team === 0 ? 0xff8294 : 0x8ed0ff));

        visual.chargeRing.visible = charge > 0.005;
        visual.chargeRingMat.opacity = charge > 0.005 ? 0.72 : 0;
        visual.chargeMat.color.setHex(fullCharge ? 0xffdc3e : (team === 0 ? 0xff6077 : 0x56b2ff));
        visual.chargeMat.emissive.setHex(fullCharge ? 0xffdc3e : (team === 0 ? 0xff304f : 0x278eff));
        const litDots = Math.ceil(charge * visual.chargeDots.length);
        visual.chargeDots.forEach((dot, i) => { dot.visible = i < litDots; });

        const ownBuff = activeBuffs[team];
        const fastActive = ownBuff && ownBuff[0] === BUFF_FAST && ownBuff[1] > 0;
        visual.fastStreaks.forEach((streak, i) => {
          streak.visible = !!fastActive;
          streak.position.z = -PADDLE_R - 14 - (i % 3) * 5 - ((now * 0.025 + i * 7) % 18);
        });
        visual.fastStreakMat.opacity = fastActive ? 0.42 + 0.22 * (0.5 + 0.5 * Math.sin(now * 0.02)) : 0;
        let effectColor = null;
        if (ownBuff && ownBuff[0] >= 0 && ownBuff[0] < BUFF_COLORS.length && ownBuff[1] > 0) {
          effectColor = BUFF_COLORS[ownBuff[0]];
          visual.buffMat.opacity = ownBuff[1] <= BUFF_BLINK_WARN && Math.sin(now * 0.018 + team) < -0.15 ? 0.22 : 0.9;
        } else if (isSlowed(activeBuffs, team)) {
          effectColor = BUFF_COLORS[BUFF_SLOW];
          visual.buffMat.opacity = 0.85;
        } else if (isDisarmed(activeBuffs, team)) {
          effectColor = BUFF_COLORS[BUFF_DISARM];
          visual.buffMat.opacity = 0.85;
        } else if (radiusScale < 0.98) {
          effectColor = BUFF_COLORS[BUFF_TINI];
          visual.buffMat.opacity = 0.85;
        }
        visual.buffRing.visible = !!effectColor;
        if (effectColor) {
          visual.buffMat.color.set(effectColor);
          visual.buffMat.emissive.set(effectColor);
        }

        const held = (state.buffs_held || [-1, -1])[team];
        visual.storedBadge.visible = Number.isInteger(held) && held >= 0 && held < BUFF_COLORS.length;
        visual.storedIcon.visible = visual.storedBadge.visible;
        if (visual.storedBadge.visible) {
          visual.storedMat.color.set(BUFF_COLORS[held]);
          visual.storedMat.emissive.set(BUFF_COLORS[held]);
          const texture = this._getPickupTexture(held);
          if (visual.storedIconMat.map !== texture) {
            visual.storedIconMat.map = texture;
            visual.storedIconMat.needsUpdate = true;
          }
          this._updateBuffTag(visual, 'storedTag', {
            kind: held, label: 'STORED', detail: `${BUFF_NAMES[held]} · READY`, color: BUFF_COLORS[held],
          });
        } else {
          this._updateBuffTag(visual, 'storedTag', null);
        }

        let activeStatus = null;
        if (ownBuff && ownBuff[0] >= 0 && ownBuff[0] < BUFF_NAMES.length && ownBuff[1] > 0) {
          activeStatus = { kind: ownBuff[0], label: 'ACTIVE', detail: `${BUFF_NAMES[ownBuff[0]]} · ${Math.ceil(ownBuff[1])}s`, color: BUFF_COLORS[ownBuff[0]] };
        } else if (isSlowed(activeBuffs, team)) {
          const rivalTime = activeBuffs[1 - team] && activeBuffs[1 - team][1];
          activeStatus = { kind: BUFF_SLOW, label: 'RIVAL EFFECT', detail: `SLOWED · ${Math.ceil(rivalTime || 0)}s`, color: BUFF_COLORS[BUFF_SLOW] };
        } else if (isDisarmed(activeBuffs, team)) {
          const rivalTime = activeBuffs[1 - team] && activeBuffs[1 - team][1];
          activeStatus = { kind: BUFF_DISARM, label: 'RIVAL EFFECT', detail: `DISARMED · ${Math.ceil(rivalTime || 0)}s`, color: BUFF_COLORS[BUFF_DISARM] };
        } else if (radiusScale < 0.98) {
          activeStatus = { kind: BUFF_TINI, label: 'RIVAL EFFECT', detail: 'SHRUNK', color: BUFF_COLORS[BUFF_TINI] };
        }
        this._updateBuffTag(visual, 'activeTag', activeStatus);

        const pulseT = Number(pad[4]) || 0;
        visual.pulseRing.visible = pulseT > 0;
        if (pulseT > 0) {
          const progress = clamp(1 - pulseT / PULSE_TIME, 0, 1);
          const ease = 1 - Math.pow(1 - progress, 3);
          const maxRadius = Math.max(PULSE_R + PULSE_BONUS * (Number(pad[5]) || 0), statePaddleRadius(state, team));
          const pulseRadius = statePaddleRadius(state, team) + (maxRadius - statePaddleRadius(state, team)) * ease;
          visual.pulseRing.scale.setScalar(pulseRadius);
          visual.pulseMat.opacity = Math.pow(1 - progress, 1.15) * 0.88;
        }
      }
    }

    this._updateGoalVisuals(state);

    // Follow the actual local paddle. Blue is bottom for normal/client/CPU view;
    // host POV follows red from the opposite end of the same rink.
    const localTeam = opts.flipped ? 0 : 1;
    const localPad = pads[localTeam] || [];
    const playerX = Number.isFinite(localPad[0]) ? localPad[0] : CENTER_X;
    const playerZ = paddleY(localTeam, Number(localPad[2]) || 0, Number(localPad[3]) || 0);
    const direction = localTeam === 1 ? -1 : 1;
    const targetCamX = playerX;
    const targetCamY = CAMERA_HEIGHT;
    const targetCamZ = playerZ - direction * CAMERA_DISTANCE;
    const targetLookX = playerX;
    const targetLookY = 0;
    const targetLookZ = playerZ + direction * LOOK_AHEAD;
    this.camX += (targetCamX - this.camX) * CAMERA_LERP;
    this.camY += (targetCamY - this.camY) * CAMERA_LERP;
    this.camZ += (targetCamZ - this.camZ) * CAMERA_LERP;
    this.lookX += (targetLookX - this.lookX) * CAMERA_LERP;
    this.lookY += (targetLookY - this.lookY) * CAMERA_LERP;
    this.lookZ += (targetLookZ - this.lookZ) * CAMERA_LERP;
    this.camera.position.set(this.camX, this.camY, this.camZ);
    this.camera.lookAt(this.lookX, this.lookY, this.lookZ);

    const fogActive = state.buffs_active || [];
    const blockRed = antidoteActive(fogActive, 0);
    const blockBlue = antidoteActive(fogActive, 1);
    const fogTime = Math.max(0, Number(state.fog_time) || 0);
    const fogVis = fogTime > 0 ? clamp(Math.min(FOG_DURATION - fogTime, fogTime) / 0.45, 0, 1) : 0;
    const seconds = now / 1000;
    for (const cloud of this.fogClouds) {
      const z = cloud.baseZ + Math.sin(seconds * 0.28 + cloud.phase) * 34;
      const protectedSide = (z < CENTER_Y && blockRed) || (z >= CENTER_Y && blockBlue);
      cloud.sprite.visible = fogVis > 0.01 && !protectedSide;
      cloud.sprite.position.set(
        cloud.baseX + Math.sin(seconds * 0.22 + cloud.phase) * 36,
        13 + (cloud.phase % 4) * 10 + Math.sin(seconds * 0.7 + cloud.phase) * 5,
        z,
      );
      cloud.sprite.material.opacity = fogVis * (0.42 + 0.12 * Math.sin(cloud.phase * 2));
      cloud.sprite.scale.set(cloud.width * (1 + 0.08 * Math.sin(seconds + cloud.phase)), cloud.height, 1);
    }

    const exploding = state.phase === 'explode' && Number.isInteger(state.explode_team);
    this.explosionGroup.visible = false;
    this.explosionFlash.visible = false;
    if (exploding) {
      const team = state.explode_team;
      const pad = pads[team] || [];
      const x = Number.isFinite(pad[0]) ? pad[0] : CENTER_X;
      const z = paddleY(team, Number(pad[2]) || 0, Number(pad[3]) || 0);
      const elapsed = Math.max(0, EXPLODE_TOTAL - (Number(state.timer) || 0));
      const u = clamp(elapsed / EXPLODE_CLOUD_TIME, 0, 1);
      const alpha = u < 0.20 ? 0.98 : 0.98 * Math.pow(1 - (u - 0.20) / 0.80, 1.25);
      const expand = 0.55 + 0.85 * (1 - Math.pow(1 - u, 3));
      this.explosionGroup.position.set(x, 24, z);
      this.explosionGroup.rotation.y = (team === 0 ? 0.3 : 1.1) + u * 0.45;
      this.explosionGroup.visible = elapsed < EXPLODE_CLOUD_TIME && alpha > 0.004;
      for (const puff of this.explosionPuffs) {
        const distance = puff.distance * expand;
        puff.mesh.position.set(
          Math.cos(puff.angle) * distance * 1.45,
          Math.sin(puff.angle) * distance * 0.78,
          Math.sin(puff.angle * 1.6) * distance * 0.5,
        );
        const size = puff.radius * (0.9 + 0.2 * u);
        puff.mesh.scale.set(size, size, size * 0.82);
        puff.mesh.material.opacity = alpha * puff.alpha;
      }
      if (elapsed < 0.18) {
        const flashProgress = elapsed / 0.18;
        const radius = 26 + 74 * (1 - Math.pow(1 - flashProgress, 3));
        this.explosionFlash.visible = true;
        this.explosionFlash.position.set(x, 4.5, z);
        this.explosionFlash.scale.setScalar(radius);
        this.explosionFlash.material.opacity = (1 - flashProgress) * 0.9;
      }
    }

    this._updateTransientEffects(state, view, now);
    this._updatePickups(state, now);
  }

  _updateTransientEffects(state, view, now) {
    const puck = state.puck || [CENTER_X, CENTER_Y];
    const stuckTeam = state.puck_stuck;
    this.stickTether.visible = stuckTeam === 0 || stuckTeam === 1;
    this.stickHalo.visible = this.stickTether.visible;
    if (this.stickTether.visible) {
      const pad = (state.pads || [])[stuckTeam] || [];
      const points = this.stickTether.geometry.attributes.position.array;
      points[0] = Number(pad[0]) || CENTER_X;
      points[1] = 22;
      points[2] = paddleY(stuckTeam, Number(pad[2]) || 0, Number(pad[3]) || 0);
      points[3] = puck[0];
      points[4] = PUCK_R + 3;
      points[5] = puck[1];
      this.stickTether.geometry.attributes.position.needsUpdate = true;
      this.stickTether.computeLineDistances();
      this.stickHalo.position.set(puck[0], 4.5, puck[1]);
    }

    const lastToucher = state.puck_last_toucher;
    const hasToucher = lastToucher === 0 || lastToucher === 1;
    this.puckTouchMat.color.setHex(lastToucher === 0 ? 0xff3a5a : 0x3696ff);
    this.puckTouchDots.forEach((dot, i) => {
      dot.visible = hasToucher;
      if (!hasToucher) return;
      const angle = -Math.PI * 0.82 + (Math.PI * 0.64 * i) / (this.puckTouchDots.length - 1);
      dot.position.set(puck[0] + Math.cos(angle) * (PUCK_R + 8), 4.2, puck[1] + Math.sin(angle) * (PUCK_R + 8));
    });

    let count = 0;
    const addPoint = (x, y, z, colorValue, fade) => {
      if (count >= this.effectCapacity) return;
      const color = new this.three.Color(colorValue);
      const offset = count * 3;
      this.effectPositions[offset] = x;
      this.effectPositions[offset + 1] = y;
      this.effectPositions[offset + 2] = z;
      this.effectColors[offset] = color.r * fade;
      this.effectColors[offset + 1] = color.g * fade;
      this.effectColors[offset + 2] = color.b * fade;
      count++;
    };
    for (const particle of view?.particles || []) {
      const fade = clamp(Number(particle.life) / Math.max(0.001, Number(particle.maxLife)), 0, 1);
      addPoint(particle.x, 6 + (Number(particle.size) || 1) * 1.4, particle.y, particle.color || '#ffffff', fade);
    }
    const trail = view?.trail || [];
    trail.forEach(([x, z], i) => {
      const fade = ((i + 1) / Math.max(1, trail.length)) ** 2 * 0.72;
      addPoint(x, 5, z, '#ffdc3e', fade);
    });
    this.effectGeometry.setDrawRange(0, count);
    this.effectGeometry.attributes.position.needsUpdate = true;
    this.effectGeometry.attributes.color.needsUpdate = true;
  }

  _updateGoalVisuals(state) {
    const active = state.buffs_active || [];
    for (let team = 0; team < 2; team++) {
      const half = goalHalfWidth(active, team) + 8;
      const ratio = half / (BASE_GOAL_HALF + 8);
      const zoneRatio = half / BASE_GOAL_HALF;
      const segment = (ARENA_W - half * 2) / 2;
      const rails = this.goalRailParts[team];
      const centers = [ARENA_LEFT + segment / 2, ARENA_RIGHT - segment / 2];
      for (let side = 0; side < 2; side++) {
        const parts = rails[side];
        parts.rail.position.x = centers[side];
        parts.rail.scale.x = segment / this.goalRailBaseSegment;
        parts.cap.position.x = centers[side];
        parts.cap.scale.x = segment / this.goalRailBaseSegment;
        parts.strip.position.x = centers[side];
        parts.strip.scale.x = (segment - 12) / (this.goalRailBaseSegment - 12);
      }
      for (const post of this.goalPostMeshes[team]) post.mesh.position.x = CENTER_X + post.side * half;
      for (const item of this.goalRailBolts[team]) {
        item.bolt.position.x = item.side < 0 ? ARENA_LEFT + segment * item.fraction : ARENA_RIGHT - segment * item.fraction;
      }
      this.goalZoneMeshes[team].scale.x = zoneRatio;
      this.goalNetGroups[team].scale.x = zoneRatio;

      const shield = this.fieldShieldGroups[team];
      shield.group.scale.x = (half - 8 + FIELD_MARGIN + PUCK_R) / shield.baseHalf;
      shield.group.visible = fieldActive(active, team);
      shield.group.children[0].material.opacity = 0.11 + 0.035 * (0.5 + 0.5 * Math.sin(performance.now() * 0.008 + team));
    }
  }

  _updatePickups(state, now) {
    const THREE = this.three;
    const wanted = [];
    for (const item of state.buffs_field || []) {
      wanted.push({ x: item[2], z: item[3], icon: item[1], color: BUFF_COLORS[item[1]] || BUFF_COLORS[BUFF_ANTIDOTE], kind: 'buff', ttl: item[4], age: item[5] });
    }
    for (const item of state.debuffs_field || []) {
      wanted.push({ x: item[1], z: item[2], icon: 'skull', color: '#ff304e', kind: 'debuff', ttl: item[3], age: item[4] });
    }
    const signature = wanted.map((item) => `${item.kind}:${item.icon}:${item.x}:${item.z}`).join('|');
    if (signature === this.pickupSignature) {
      this.pickupObjects.forEach((group, i) => {
        group.userData.ttl = Number(wanted[i]?.ttl) || 0;
        group.userData.age = Number(wanted[i]?.age) || 0;
      });
      this._animatePickups(now);
      return;
    }
    this.pickupSignature = signature;
    for (const group of this.pickupObjects) {
      this.scene.remove(group);
      group.traverse((object) => {
        if (object.geometry) object.geometry.dispose();
        if (object.material) object.material.dispose();
      });
    }
    this.pickupObjects = [];
    this.buffMeshes = [];
    this.debuffMeshes = [];

    for (const item of wanted) {
      const isDebuff = item.kind === 'debuff';
      const group = new THREE.Group();
      const color = isDebuff ? '#ff304e' : item.color;
      const bright = isDebuff ? '#ffb0bc' : (BUFF_BRIGHT[item.icon] || '#ffffff');
      const dark = isDebuff ? '#05050a' : (BUFF_DARK[item.icon] || '#101018');
      const shadow = new THREE.Mesh(new THREE.BoxGeometry(BUFF_HALF * 2 + 5, 7, BUFF_HALF * 2 + 5), new THREE.MeshBasicMaterial({ color: 0x02040b }));
      shadow.position.set(2, 1, 2);
      group.add(shadow);
      const rimMat = isDebuff
        ? new THREE.MeshStandardMaterial({ color: 0x171820, emissive: 0xff304e, emissiveIntensity: 0.52, metalness: 0.48, roughness: 0.28 })
        : new THREE.MeshStandardMaterial({ color: bright, emissive: color, emissiveIntensity: 0.45, metalness: 0.28, roughness: 0.34 });
      const rim = new THREE.Mesh(new THREE.BoxGeometry(BUFF_HALF * 2 + 5, 8, BUFF_HALF * 2 + 5), rimMat);
      rim.position.y = 4;
      group.add(rim);
      const faceMat = isDebuff
        ? new THREE.MeshStandardMaterial({ color: 0x07080c, emissive: 0x25030a, emissiveIntensity: 0.18, metalness: 0.3, roughness: 0.3 })
        : new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.3, metalness: 0.25, roughness: 0.32 });
      const face = new THREE.Mesh(new THREE.BoxGeometry(BUFF_HALF * 2 + 1, 8, BUFF_HALF * 2 + 1), faceMat);
      face.position.y = 4.7;
      group.add(face);
      const inset = new THREE.Mesh(new THREE.BoxGeometry(BUFF_HALF * 1.54, 2, BUFF_HALF * 1.54), new THREE.MeshBasicMaterial({ color: isDebuff ? 0x030407 : dark }));
      inset.position.y = 9.2;
      group.add(inset);
      if (isDebuff) {
        const bombFrameMat = new THREE.MeshBasicMaterial({ color: 0xff304e });
        const frameSize = BUFF_HALF * 1.7;
        for (const sign of [-1, 1]) {
          const edgeH = new THREE.Mesh(new THREE.BoxGeometry(frameSize, 1.6, 1.6), bombFrameMat);
          edgeH.position.set(0, 10.1, sign * frameSize / 2);
          const edgeV = new THREE.Mesh(new THREE.BoxGeometry(1.6, 1.6, frameSize), bombFrameMat);
          edgeV.position.set(sign * frameSize / 2, 10.1, 0);
          group.add(edgeH, edgeV);
        }
      }
      const iconMaterial = new THREE.MeshBasicMaterial({ map: this._getPickupTexture(item.icon), transparent: true, side: THREE.DoubleSide, toneMapped: false });
      const icon = new THREE.Mesh(new THREE.PlaneGeometry(BUFF_HALF * 1.52, BUFF_HALF * 1.52), iconMaterial);
      icon.rotation.x = -Math.PI / 2;
      icon.position.y = 10.4;
      group.add(icon);
      const glow = new THREE.Mesh(new THREE.CircleGeometry(BUFF_HALF * 1.9, 32), new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.18, depthWrite: false, side: THREE.DoubleSide }));
      glow.rotation.x = -Math.PI / 2;
      glow.position.y = 0.6;
      group.add(glow);
      group.position.set(item.x, 2.5, item.z);
      group.userData = { baseY: 2.5, phase: (item.x * 0.03 + item.z * 0.02) % (Math.PI * 2), ttl: Number(item.ttl) || 0, age: Number(item.age) || 0, glowMaterial: glow.material };
      group.traverse((object) => { if (object.isMesh) object.castShadow = true; });
      this.scene.add(group);
      this.pickupObjects.push(group);
      (isDebuff ? this.debuffMeshes : this.buffMeshes).push(group);
    }
    this._animatePickups(now);
  }

  _getPickupTexture(kind) {
    const key = kind === 'skull' ? 'skull' : `buff-${kind}`;
    if (this.pickupTextures.has(key)) return this.pickupTextures.get(key);
    const THREE = this.three;
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 128;
    const ctx = canvas.getContext('2d');
    const rounded = (x, y, w, h, r, color) => {
      ctx.beginPath();
      ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r);
      ctx.arcTo(x + w, y + h, x, y + h, r); ctx.arcTo(x, y + h, x, y, r);
      ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
      ctx.fillStyle = color; ctx.fill();
    };
    if (kind === 'skull') {
      rounded(5, 5, 118, 118, 18, '#ff304e');
      rounded(12, 12, 104, 104, 14, '#08090d');
      rounded(21, 21, 86, 86, 11, '#030407');
      ctx.beginPath();
      ctx.moveTo(20, 34); ctx.arcTo(20, 20, 34, 20, 10); ctx.lineTo(94, 20);
      ctx.arcTo(108, 20, 108, 34, 10); ctx.lineTo(108, 94);
      ctx.arcTo(108, 108, 94, 108, 10); ctx.lineTo(34, 108);
      ctx.arcTo(20, 108, 20, 94, 10); ctx.closePath();
      ctx.strokeStyle = '#ff405e'; ctx.lineWidth = 5; ctx.stroke();
      ctx.fillStyle = '#f4f4fb';
      ctx.beginPath(); ctx.arc(64, 59, 27, Math.PI, 0); ctx.lineTo(91, 73); ctx.arc(64, 73, 27, 0, Math.PI); ctx.closePath(); ctx.fill();
      rounded(42, 69, 44, 25, 5, '#f4f4fb');
      ctx.fillStyle = '#11131a';
      ctx.beginPath(); ctx.arc(53, 60, 6, 0, Math.PI * 2); ctx.arc(75, 60, 6, 0, Math.PI * 2); ctx.fill();
      ctx.beginPath(); ctx.moveTo(64, 67); ctx.lineTo(59, 75); ctx.lineTo(69, 75); ctx.closePath(); ctx.fill();
      ctx.strokeStyle = '#11131a'; ctx.lineWidth = 3;
      for (const x of [54, 64, 74]) { ctx.beginPath(); ctx.moveTo(x, 82); ctx.lineTo(x, 91); ctx.stroke(); }
    } else {
      const color = BUFF_COLORS[kind] || '#39e6d0';
      const bright = BUFF_BRIGHT[kind] || '#ffffff';
      const dark = BUFF_DARK[kind] || '#101018';
      rounded(5, 5, 118, 118, 17, bright);
      rounded(11, 11, 106, 106, 13, color);
      rounded(23, 23, 82, 82, 10, dark);
      rounded(28, 28, 72, 4, 2, bright);
      ctx.save();
      ctx.translate(64, 67);
      ctx.lineCap = 'round'; ctx.lineJoin = 'round';
      if (kind === BUFF_FAST) {
        ctx.beginPath(); ctx.moveTo(6, -33); ctx.lineTo(-14, -3); ctx.lineTo(-2, -3); ctx.lineTo(-8, 32); ctx.lineTo(18, -7); ctx.lineTo(4, -7); ctx.closePath();
        ctx.fillStyle = '#f2fff6'; ctx.fill();
      } else if (kind === BUFF_TINI) {
        ctx.fillStyle = '#f7f0ff'; ctx.fillRect(-15, -15, 30, 30);
        ctx.strokeStyle = bright; ctx.lineWidth = 6;
        for (const [x1, y1, x2, y2] of [[-39,-39,-18,-18],[39,-39,18,-18],[-39,39,-18,18],[39,39,18,18]]) {
          ctx.beginPath(); ctx.moveTo(x1,y1); ctx.lineTo(x2,y2); ctx.stroke();
        }
      } else if (kind === BUFF_BIG) {
        ctx.fillStyle = '#fff5e2'; ctx.fillRect(-9, -32, 18, 64); ctx.fillRect(-32, -9, 64, 18);
        ctx.strokeStyle = bright; ctx.lineWidth = 4; ctx.strokeRect(-42, -42, 84, 84);
      } else if (kind === BUFF_FIELD) {
        ctx.beginPath(); ctx.moveTo(0,-39); ctx.lineTo(31,-26); ctx.lineTo(28,10); ctx.quadraticCurveTo(22,34,0,42); ctx.quadraticCurveTo(-22,34,-28,10); ctx.lineTo(-31,-26); ctx.closePath();
        ctx.fillStyle = '#eef9ff'; ctx.fill(); ctx.strokeStyle = dark; ctx.lineWidth = 4; ctx.stroke();
        ctx.strokeStyle = color; ctx.lineWidth = 5; ctx.beginPath(); ctx.moveTo(0,-20); ctx.lineTo(0,23); ctx.stroke();
      } else if (kind === BUFF_DISARM) {
        ctx.strokeStyle = '#fff0f2'; ctx.lineWidth = 11; ctx.beginPath(); ctx.moveTo(-25,-25); ctx.lineTo(25,25); ctx.moveTo(25,-25); ctx.lineTo(-25,25); ctx.stroke();
      } else if (kind === BUFF_LONG) {
        ctx.fillStyle = '#fff9d6'; ctx.fillRect(-29,-25,8,50); ctx.fillRect(21,-25,8,50);
        ctx.strokeStyle = '#fff9d6'; ctx.lineWidth = 6; ctx.beginPath(); ctx.moveTo(-18,0); ctx.lineTo(18,0); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(-18,0); ctx.lineTo(-9,-12); ctx.moveTo(-18,0); ctx.lineTo(-9,12); ctx.moveTo(18,0); ctx.lineTo(9,-12); ctx.moveTo(18,0); ctx.lineTo(9,12); ctx.stroke();
      } else if (kind === BUFF_SLOW) {
        ctx.beginPath(); ctx.moveTo(-28,-26); ctx.lineTo(28,-26); ctx.lineTo(8,0); ctx.lineTo(28,26); ctx.lineTo(-28,26); ctx.lineTo(-8,0); ctx.closePath();
        ctx.fillStyle = '#fff2fa'; ctx.fill(); ctx.strokeStyle = dark; ctx.lineWidth = 4; ctx.stroke();
      } else if (kind === BUFF_STICK) {
        ctx.beginPath(); ctx.moveTo(0,-40); ctx.bezierCurveTo(-32,-8,-24,24,0,30); ctx.bezierCurveTo(24,24,32,-8,0,-40); ctx.closePath();
        ctx.fillStyle = '#fff5e8'; ctx.fill(); ctx.strokeStyle = dark; ctx.lineWidth = 4; ctx.stroke();
        ctx.fillStyle = bright; ctx.beginPath(); ctx.arc(-36,20,7,0,Math.PI*2); ctx.arc(36,8,6,0,Math.PI*2); ctx.fill();
      } else {
        ctx.strokeStyle = '#f0fffb'; ctx.lineWidth = 5; ctx.beginPath(); ctx.arc(0,0,34,0,Math.PI*2); ctx.stroke();
        ctx.fillStyle = '#f2fffc'; ctx.fillRect(-6,-21,12,42); ctx.fillRect(-21,-6,42,12);
      }
      ctx.restore();
    }
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    this.pickupTextures.set(key, texture);
    return texture;
  }

  _updateBuffTag(visual, slot, status) {
    const sprite = visual[`${slot}Sprite`];
    const material = visual[`${slot}Mat`];
    if (!status) {
      sprite.visible = false;
      return;
    }
    const key = `${status.kind}|${status.label}|${status.detail}|${status.color}`;
    if (visual[`${slot}Key`] !== key) {
      const previous = visual[`${slot}Texture`];
      if (previous) previous.dispose();
      const canvas = document.createElement('canvas');
      canvas.width = 288;
      canvas.height = 88;
      const ctx = canvas.getContext('2d');
      const round = (x, y, w, h, r) => {
        ctx.beginPath();
        ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r);
        ctx.arcTo(x + w, y + h, x, y + h, r); ctx.arcTo(x, y + h, x, y, r);
        ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
      };
      round(2, 2, 284, 84, 15);
      ctx.fillStyle = 'rgba(5,11,24,0.94)'; ctx.fill();
      ctx.lineWidth = 3; ctx.strokeStyle = status.color; ctx.stroke();
      const icon = this._getPickupTexture(status.kind).image;
      ctx.drawImage(icon, 11, 10, 68, 68);
      ctx.fillStyle = 'rgba(220,232,250,0.78)';
      ctx.font = '700 17px "DejaVu Sans Mono", monospace';
      ctx.textAlign = 'left';
      ctx.fillText(status.label, 92, 34, 178);
      ctx.fillStyle = status.color;
      ctx.font = '700 23px "DejaVu Sans Mono", monospace';
      ctx.fillText(status.detail, 92, 65, 178);
      const texture = new this.three.CanvasTexture(canvas);
      texture.colorSpace = this.three.SRGBColorSpace;
      visual[`${slot}Texture`] = texture;
      visual[`${slot}Key`] = key;
      material.map = texture;
      material.needsUpdate = true;
    }
    sprite.visible = true;
  }

  _animatePickups(now) {
    for (const group of this.pickupObjects) {
      const { phase, baseY, ttl, age, glowMaterial } = group.userData;
      const pop = age < 0.24 ? 0.35 + 0.65 * clamp(age / 0.24, 0, 1) : 1;
      const blink = ttl <= BUFF_BLINK_TIME ? (0.25 + 0.75 * (0.5 + 0.5 * Math.sin(now * 0.018 + phase))) : 1;
      group.visible = blink > 0.3;
      group.position.y = baseY + Math.sin(now * 0.003 + phase) * 2;
      group.rotation.y = Math.sin(now * 0.0015 + phase) * 0.12;
      group.scale.setScalar(pop);
      glowMaterial.opacity = 0.12 + 0.13 * (0.5 + 0.5 * Math.sin(now * 0.004 + phase));
    }
  }

  showToast(text, duration = 1.6) {
    this.toastText = text;
    this.toastUntil = performance.now() + duration * 1000;
  }

  handleKeyDown(e) {
    if (e.code === 'KeyV') this.setRenderMode(this.renderMode === '3d' ? '2d' : '3d');
  }

  setRenderMode(value) {
    this.renderMode = value === '3d' ? '3d' : '2d';
    try { localStorage.setItem('hockeyplus-render', this.renderMode); } catch (error) { /* private browsing */ }
    if (this.webglCanvas) this.webglCanvas.style.display = this.renderMode === '3d' && !this._failed ? 'block' : 'none';
    this.gameCanvas.style.backgroundColor = this.renderMode === '3d' ? 'transparent' : '#020308';
    this.gameCanvas.style.zIndex = this.renderMode === '3d' ? '2' : '';
    this.showToast(`3D VIEW ${this.renderMode.toUpperCase()}`);
  }

  getRenderMode() { return this.renderMode; }
}
