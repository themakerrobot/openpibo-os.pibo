# three-pibo.min.js

도구(파이보) [동작] 3D 화면(`../motion3d.js`)이 쓰는 three.js **r160**(MIT, `LICENSE-three.txt`) 묶음.
r160 은 WebGL1 을 지원하는 마지막 판이다(r163 에서 뺐다) — iPadOS 14 등 오래된 태블릿 때문에 올리지 말 것.
`examples/jsm` 은 ES 모듈뿐이라(importmap 은 오래된 Safari 에 없다) esbuild 로 IIFE 하나로 묶었다. 전역 `window.PIBO3`.

```bash
npm i three@0.160.0 esbuild@0.24.0
cat > entry.js <<'JS'
import { Scene, PerspectiveCamera, WebGLRenderer, Group, Mesh, MeshStandardMaterial, Color, Vector3, Vector2,
  HemisphereLight, DirectionalLight, GridHelper, Box3, MathUtils, Raycaster } from 'three';
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader.js';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { toCreasedNormals } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
window.PIBO3 = { Scene, PerspectiveCamera, WebGLRenderer, Group, Mesh, MeshStandardMaterial, Color, Vector3, Vector2,
  HemisphereLight, DirectionalLight, GridHelper, Box3, MathUtils, Raycaster, STLLoader, OrbitControls, toCreasedNormals, REVISION: '160' };
JS
npx esbuild entry.js --bundle --minify --format=iife --target=es2017,safari14,chrome88,firefox78 --legal-comments=none --outfile=three-pibo.min.js
```
그 뒤 첫 줄에 판·라이선스 주석을 붙인다. 쓰는 것을 늘리면 `entry.js` 에 더하고 다시 묶을 것.
