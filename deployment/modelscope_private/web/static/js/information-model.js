(function () {
  'use strict';

  function start() {
    var canvas = document.getElementById('informationCanvas');
    var scene = document.getElementById('informationScene');
    var landing = document.getElementById('landing');
    var pauseButton = document.getElementById('pauseModel');
    var resetButton = document.getElementById('resetModel');
    var hint = document.getElementById('modelHint');
    if (!canvas || !scene || !landing) return;

    var TAU = Math.PI * 2;
    var DEFAULT_YAW = -0.48;
    var DEFAULT_PITCH = 0.54;
    var motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
    var reducedMotion = motionQuery.matches;
    var gl = null;
    var resources = null;
    var frame = null;
    var lastFrame = 0;
    var elapsed = 0;
    var yaw = DEFAULT_YAW;
    var pitch = DEFAULT_PITCH;
    var paused = false;
    var dragging = false;
    var activePointer = null;
    var previousPointer = null;
    var lastInteraction = 0;
    var failed = false;
    var contextLost = false;
    var pixelRatio = 1;
    var viewProjection = null;
    var camera = [0, 0, 5.35];
    var particleCount = 24;
    var particlePositions = new Float32Array(particleCount * 3);

    canvas.setAttribute('aria-label', '可拖拽旋转的多层三维信息流形；也可使用方向键调整视角');
    canvas.setAttribute('tabindex', '0');

    function setHint(text) {
      if (hint) hint.textContent = text;
    }

    function updateControls() {
      if (failed || contextLost) return;
      if (pauseButton) {
        pauseButton.disabled = reducedMotion;
        pauseButton.textContent = reducedMotion ? '静态' : (paused ? '继续' : '暂停');
        pauseButton.setAttribute('aria-label', reducedMotion ? '已遵循系统减少动态效果设置' : (paused ? '继续三维动画' : '暂停三维动画'));
        pauseButton.setAttribute('aria-pressed', paused ? 'true' : 'false');
      }
      if (reducedMotion) setHint('已启用静态模式 · 可拖动旋转');
      else if (paused) setHint('动画已暂停 · 仍可拖动旋转');
      else setHint('拖动探索三维信息曲面');
    }

    function stopFrame() {
      if (frame !== null) cancelAnimationFrame(frame);
      frame = null;
      lastFrame = 0;
    }

    function canAnimate() {
      return !failed && !contextLost && !paused && !reducedMotion && !document.hidden && !landing.hidden;
    }

    function animate(now) {
      frame = null;
      if (!canAnimate()) return;
      var delta = lastFrame ? Math.min((now - lastFrame) / 1000, 0.05) : 0;
      lastFrame = now;
      elapsed += delta;
      if (!dragging && now - lastInteraction > 1400) yaw += delta * 0.052;
      render();
      if (canAnimate()) frame = requestAnimationFrame(animate);
    }

    function updateLoop() {
      stopFrame();
      if (canAnimate()) frame = requestAnimationFrame(animate);
      else if (!failed && !contextLost && !document.hidden && !landing.hidden) render();
    }

    function showFailure(message, error) {
      failed = true;
      stopFrame();
      setHint(message);
      if (pauseButton) pauseButton.disabled = true;
      if (resetButton) resetButton.disabled = true;
      canvas.setAttribute('aria-label', message);
      scene.setAttribute('data-model-status', 'unavailable');
      if (error && window.console && console.error) console.error('[information-model]', error);
    }

    function compileShader(type, source, label) {
      var shader = gl.createShader(type);
      if (!shader) throw new Error('无法创建' + label + '着色器');
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
        var log = gl.getShaderInfoLog(shader) || '无编译日志';
        gl.deleteShader(shader);
        var error = new Error(label + '着色器编译失败：' + log);
        error.userMessage = '三维着色器编译失败，请更新浏览器、显卡驱动或启用硬件加速。';
        throw error;
      }
      return shader;
    }

    function createProgram(vertexSource, fragmentSource, attributes, label) {
      var vertex = null;
      var fragment = null;
      var program = null;
      try {
        vertex = compileShader(gl.VERTEX_SHADER, vertexSource, label + '顶点');
        fragment = compileShader(gl.FRAGMENT_SHADER, fragmentSource, label + '片元');
        program = gl.createProgram();
        if (!program) throw new Error('无法创建' + label + '着色器程序');
        gl.attachShader(program, vertex);
        gl.attachShader(program, fragment);
        Object.keys(attributes).forEach(function (name) {
          gl.bindAttribLocation(program, attributes[name], name);
        });
        gl.linkProgram(program);
        if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
          var log = gl.getProgramInfoLog(program) || '无链接日志';
          var linkError = new Error(label + '着色器链接失败：' + log);
          linkError.userMessage = '三维着色器链接失败，请更新浏览器、显卡驱动或启用硬件加速。';
          throw linkError;
        }
        return program;
      } finally {
        if (vertex) gl.deleteShader(vertex);
        if (fragment) gl.deleteShader(fragment);
      }
    }

    function uniformMap(program, names) {
      var result = {};
      names.forEach(function (name) { result[name] = gl.getUniformLocation(program, name); });
      return result;
    }

    function createBuffer(data, usage) {
      var buffer = gl.createBuffer();
      if (!buffer) throw new Error('无法创建三维模型缓冲区');
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.bufferData(gl.ARRAY_BUFFER, data, usage || gl.STATIC_DRAW);
      return buffer;
    }

    function subtract(a, b) {
      return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
    }

    function cross(a, b) {
      return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    }

    function normalize(v) {
      var length = Math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) || 1;
      return [v[0] / length, v[1] / length, v[2] / length];
    }

    // Three closed, corrugated ribbons share a curled centre line. The changing
    // cross-section twists through radial and vertical directions in real 3D.
    function surfacePoint(u, v, layer) {
      var phase = layer * 0.63;
      var cu = Math.cos(u);
      var su = Math.sin(u);
      var gather = 1 - 0.15 * Math.cos(u - 0.4 + phase);
      var across = v * (0.58 + layer * 0.025) * gather;
      var twist = 0.92 * Math.sin(u + phase) + 0.43 * Math.sin(2 * u - layer * 0.48) + 0.12;
      var ct = Math.cos(twist);
      var st = Math.sin(twist);
      var fold = (0.085 * Math.sin(3 * u + v * 1.8 + phase) + 0.035 * Math.sin(7 * u - v * 3.2)) * (1 - v * v);
      var radius = 1.13 + layer * 0.105 + 0.075 * Math.sin(3 * u + phase) + across * ct + fold * st;
      var y = 0.18 * Math.sin(2 * u + phase) + 0.075 * Math.cos(3 * u - phase) + layer * 0.18 + across * st + fold * ct;
      return [radius * cu, y, radius * su];
    }

    function surfaceNormal(u, v, layer) {
      var e = 0.002;
      var tangentU = subtract(surfacePoint(u + e, v, layer), surfacePoint(u - e, v, layer));
      var tangentV = subtract(surfacePoint(u, Math.min(1, v + e), layer), surfacePoint(u, Math.max(-1, v - e), layer));
      return normalize(cross(tangentU, tangentV));
    }

    function buildSurface() {
      var positions = [];
      var normals = [];
      var uvs = [];
      var layers = [];
      var indices = [];
      var uSegments = 160;
      var vSegments = 20;
      var vertexOffset = 0;
      [-1, 0, 1].forEach(function (layer) {
        var i;
        var j;
        for (i = 0; i <= uSegments; i += 1) {
          var u = i / uSegments * TAU;
          for (j = 0; j <= vSegments; j += 1) {
            var v = j / vSegments * 2 - 1;
            var point = surfacePoint(u, v, layer);
            var normal = surfaceNormal(u, v, layer);
            positions.push(point[0], point[1], point[2]);
            normals.push(normal[0], normal[1], normal[2]);
            uvs.push(i / uSegments, j / vSegments);
            layers.push(layer);
          }
        }
        for (i = 0; i < uSegments; i += 1) {
          for (j = 0; j < vSegments; j += 1) {
            var a = vertexOffset + i * (vSegments + 1) + j;
            var b = a + vSegments + 1;
            indices.push(a, b, a + 1, b, b + 1, a + 1);
          }
        }
        vertexOffset += (uSegments + 1) * (vSegments + 1);
      });
      var indexBuffer = gl.createBuffer();
      if (!indexBuffer) throw new Error('无法创建三维曲面索引缓冲区');
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, indexBuffer);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(indices), gl.STATIC_DRAW);
      return {
        position: createBuffer(new Float32Array(positions)),
        normal: createBuffer(new Float32Array(normals)),
        uv: createBuffer(new Float32Array(uvs)),
        layer: createBuffer(new Float32Array(layers)),
        index: indexBuffer,
        count: indices.length
      };
    }

    function buildNetwork() {
      var positions = [];
      var info = [];

      function vertex(u, v, layer, strength) {
        var point = surfacePoint(u, v, layer);
        var normal = surfaceNormal(u, v, layer);
        positions.push(point[0] + normal[0] * 0.012, point[1] + normal[1] * 0.012, point[2] + normal[2] * 0.012);
        info.push(u / TAU, (v + 1) * 0.5, strength);
      }

      [-1, 0, 1].forEach(function (layer) {
        var rails = [-1, -0.55, 0, 0.55, 1];
        rails.forEach(function (v, railIndex) {
          var strength = railIndex === 2 ? 0.82 : (railIndex === 0 || railIndex === 4 ? 0.48 : 0.38);
          for (var i = 0; i < 180; i += 1) {
            vertex(i / 180 * TAU, v, layer, strength);
            vertex((i + 1) / 180 * TAU, v, layer, strength);
          }
        });
        for (var j = 0; j < 32; j += 1) {
          var u = j / 32 * TAU;
          for (var k = 0; k < 16; k += 1) {
            vertex(u, k / 16 * 2 - 1, layer, 0.19);
            vertex(u, (k + 1) / 16 * 2 - 1, layer, 0.19);
          }
        }
      });
      return {
        position: createBuffer(new Float32Array(positions)),
        info: createBuffer(new Float32Array(info)),
        count: positions.length / 3
      };
    }

    function buildParticles() {
      var sizes = new Float32Array(particleCount);
      for (var i = 0; i < particleCount; i += 1) sizes[i] = i % 6 === 0 ? 11.5 : 5.2 + (i % 5) * 0.8;
      return {
        position: createBuffer(particlePositions, gl.DYNAMIC_DRAW),
        size: createBuffer(sizes),
        count: particleCount
      };
    }

    var flowPosition = [
      'uniform float uTime;',
      'vec3 flowPosition(vec3 p) {',
      '  float angle = atan(p.z, p.x);',
      '  float rolling = sin(angle * 3.0 - uTime * 0.82 + p.y * 2.1);',
      '  float crossWave = sin(p.x * 2.7 + p.z * 1.9 - uTime * 1.08);',
      '  float counterWave = sin(p.z * 3.4 - p.x * 1.2 + uTime * 0.71);',
      '  p.xz *= 1.0 + rolling * 0.047;',
      '  p.y += crossWave * 0.115 + counterWave * 0.052 + rolling * 0.045;',
      '  return p;',
      '}'
    ].join('\n');

    var surfaceVertex = [
      'precision highp float;',
      'attribute vec3 aPosition;',
      'attribute vec3 aNormal;',
      'attribute vec2 aUv;',
      'attribute float aLayer;',
      'uniform mat4 uModel;',
      'uniform mat4 uViewProjection;',
      flowPosition,
      'varying vec3 vWorldPosition;',
      'varying vec3 vNormal;',
      'varying vec2 vUv;',
      'varying float vLayer;',
      'void main() {',
      '  vec4 world = uModel * vec4(flowPosition(aPosition), 1.0);',
      '  vWorldPosition = world.xyz;',
      '  vNormal = (uModel * vec4(aNormal, 0.0)).xyz;',
      '  vUv = aUv;',
      '  vLayer = aLayer;',
      '  gl_Position = uViewProjection * world;',
      '}'
    ].join('\n');

    var surfaceFragment = [
      '#ifdef GL_FRAGMENT_PRECISION_HIGH',
      'precision highp float;',
      '#else',
      'precision mediump float;',
      '#endif',
      'varying vec3 vWorldPosition;',
      'varying vec3 vNormal;',
      'varying vec2 vUv;',
      'varying float vLayer;',
      'uniform vec3 uCamera;',
      'uniform float uTime;',
      'void main() {',
      '  vec3 normal = normalize(vNormal);',
      '  if (!gl_FrontFacing) normal = -normal;',
      '  vec3 viewDir = normalize(uCamera - vWorldPosition);',
      '  vec3 keyDir = normalize(vec3(-0.55, 0.9, 0.72));',
      '  float key = max(dot(normal, keyDir), 0.0);',
      '  float fresnel = pow(1.0 - max(dot(normal, viewDir), 0.0), 2.4);',
      '  float flow = 0.5 + 0.5 * sin(vUv.x * 25.132741 - uTime * 1.15 + vUv.y * 5.0 + vLayer);',
      '  float crest = pow(flow, 7.0);',
      '  float veil = 0.5 + 0.5 * sin(vUv.x * 85.0 - uTime * 0.7 + sin(vUv.y * 9.0));',
      '  float edge = pow(abs(vUv.y * 2.0 - 1.0), 10.0);',
      '  vec3 color = vec3(0.008, 0.045, 0.19);',
      '  color += vec3(0.012, 0.19, 0.67) * (0.22 + key * 0.58);',
      '  color += vec3(0.025, 0.39, 1.0) * fresnel * 0.88;',
      '  color += vec3(0.08, 0.67, 1.0) * (crest * 0.34 + edge * 0.24);',
      '  color += vec3(0.08, 0.24, 0.85) * veil * 0.07;',
      '  float alpha = 0.12 + fresnel * 0.32 + edge * 0.09 + crest * 0.07;',
      '  gl_FragColor = vec4(color, alpha);',
      '}'
    ].join('\n');

    var networkVertex = [
      'precision highp float;',
      'attribute vec3 aPosition;',
      'attribute vec3 aInfo;',
      'uniform mat4 uModel;',
      'uniform mat4 uViewProjection;',
      flowPosition,
      'varying vec3 vInfo;',
      'void main() {',
      '  vInfo = aInfo;',
      '  gl_Position = uViewProjection * uModel * vec4(flowPosition(aPosition), 1.0);',
      '}'
    ].join('\n');

    var networkFragment = [
      '#ifdef GL_FRAGMENT_PRECISION_HIGH',
      'precision highp float;',
      '#else',
      'precision mediump float;',
      '#endif',
      'varying vec3 vInfo;',
      'uniform float uTime;',
      'void main() {',
      '  float wave = sin((vInfo.x * 4.0 - uTime * 0.12 + vInfo.y * 0.22) * 6.2831853);',
      '  float pulse = pow(max(wave, 0.0), 16.0);',
      '  float strength = vInfo.z;',
      '  vec3 dimBlue = vec3(0.025, 0.19, 0.62);',
      '  vec3 brightBlue = vec3(0.16, 0.76, 1.0);',
      '  vec3 color = mix(dimBlue, brightBlue, pulse);',
      '  float alpha = strength * (0.32 + pulse * 0.68);',
      '  gl_FragColor = vec4(color, alpha);',
      '}'
    ].join('\n');

    var particleVertex = [
      'precision highp float;',
      'attribute vec3 aPosition;',
      'attribute float aSize;',
      'uniform mat4 uModel;',
      'uniform mat4 uViewProjection;',
      'uniform float uPixelRatio;',
      flowPosition,
      'varying float vPulse;',
      'void main() {',
      '  gl_Position = uViewProjection * uModel * vec4(flowPosition(aPosition), 1.0);',
      '  vPulse = 0.82 + 0.18 * sin(uTime * 2.2 + aPosition.x * 4.0 + aPosition.z * 3.0);',
      '  gl_PointSize = aSize * uPixelRatio * vPulse * clamp(6.5 / gl_Position.w, 0.8, 1.5);',
      '}'
    ].join('\n');

    var particleFragment = [
      'precision mediump float;',
      'varying float vPulse;',
      'void main() {',
      '  vec2 point = gl_PointCoord - vec2(0.5);',
      '  float distanceToCenter = length(point) * 2.0;',
      '  if (distanceToCenter > 1.0) discard;',
      '  float glow = pow(1.0 - distanceToCenter, 1.45);',
      '  float core = 1.0 - smoothstep(0.0, 0.24, distanceToCenter);',
      '  vec3 color = mix(vec3(0.04, 0.42, 1.0), vec3(0.62, 0.92, 1.0), core);',
      '  gl_FragColor = vec4(color, glow * vPulse);',
      '}'
    ].join('\n');

    function setupResources() {
      var surfaceProgram = createProgram(surfaceVertex, surfaceFragment, {
        aPosition: 0, aNormal: 1, aUv: 2, aLayer: 3
      }, '蓝色能量曲面');
      var networkProgram = createProgram(networkVertex, networkFragment, {
        aPosition: 0, aInfo: 1
      }, '信息脉络');
      var particleProgram = createProgram(particleVertex, particleFragment, {
        aPosition: 0, aSize: 1
      }, '流动光点');

      resources = {
        surface: {
          program: surfaceProgram,
          uniforms: uniformMap(surfaceProgram, ['uModel', 'uViewProjection', 'uCamera', 'uTime']),
          mesh: buildSurface()
        },
        network: {
          program: networkProgram,
          uniforms: uniformMap(networkProgram, ['uModel', 'uViewProjection', 'uTime']),
          mesh: buildNetwork()
        },
        particles: {
          program: particleProgram,
          uniforms: uniformMap(particleProgram, ['uModel', 'uViewProjection', 'uPixelRatio', 'uTime']),
          mesh: buildParticles()
        }
      };
    }

    function perspective(fov, aspect, near, far) {
      var f = 1 / Math.tan(fov / 2);
      var range = 1 / (near - far);
      return new Float32Array([
        f / aspect, 0, 0, 0,
        0, f, 0, 0,
        0, 0, (far + near) * range, -1,
        0, 0, 2 * far * near * range, 0
      ]);
    }

    function lookAt(eye, target, up) {
      var z = normalize(subtract(eye, target));
      var x = normalize(cross(up, z));
      var y = cross(z, x);
      return new Float32Array([
        x[0], y[0], z[0], 0,
        x[1], y[1], z[1], 0,
        x[2], y[2], z[2], 0,
        -(x[0] * eye[0] + x[1] * eye[1] + x[2] * eye[2]),
        -(y[0] * eye[0] + y[1] * eye[1] + y[2] * eye[2]),
        -(z[0] * eye[0] + z[1] * eye[1] + z[2] * eye[2]), 1
      ]);
    }

    function multiply(a, b) {
      var out = new Float32Array(16);
      for (var column = 0; column < 4; column += 1) {
        for (var row = 0; row < 4; row += 1) {
          out[column * 4 + row] = a[row] * b[column * 4] +
            a[4 + row] * b[column * 4 + 1] +
            a[8 + row] * b[column * 4 + 2] +
            a[12 + row] * b[column * 4 + 3];
        }
      }
      return out;
    }

    function rotationX(angle) {
      var c = Math.cos(angle);
      var s = Math.sin(angle);
      return new Float32Array([1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1]);
    }

    function rotationY(angle) {
      var c = Math.cos(angle);
      var s = Math.sin(angle);
      return new Float32Array([c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1]);
    }

    function rotationZ(angle) {
      var c = Math.cos(angle);
      var s = Math.sin(angle);
      return new Float32Array([c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
    }

    function modelMatrix() {
      return multiply(rotationY(yaw), multiply(rotationX(pitch), rotationZ(-0.1)));
    }

    function bindAttribute(location, buffer, size) {
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.enableVertexAttribArray(location);
      gl.vertexAttribPointer(location, size, gl.FLOAT, false, 0, 0);
    }

    function setAttributeCount(count) {
      for (var i = 0; i < 4; i += 1) {
        if (i < count) gl.enableVertexAttribArray(i);
        else gl.disableVertexAttribArray(i);
      }
    }

    function updateParticles() {
      for (var i = 0; i < particleCount; i += 1) {
        var layer = i % 3 - 1;
        var lane = [-0.72, -0.28, 0.18, 0.68][i % 4];
        var u = (i * 2.399963 + elapsed * (0.13 + (i % 4) * 0.016)) % TAU;
        var point = surfacePoint(u, lane, layer);
        var normal = surfaceNormal(u, lane, layer);
        particlePositions[i * 3] = point[0] + normal[0] * 0.032;
        particlePositions[i * 3 + 1] = point[1] + normal[1] * 0.032;
        particlePositions[i * 3 + 2] = point[2] + normal[2] * 0.032;
      }
      gl.bindBuffer(gl.ARRAY_BUFFER, resources.particles.mesh.position);
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, particlePositions);
    }

    function render() {
      if (!gl || !resources || failed || contextLost || document.hidden || landing.hidden) return;
      if (canvas.width < 2 || canvas.height < 2) return;
      var model = modelMatrix();
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      gl.disable(gl.CULL_FACE);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE);
      gl.depthMask(false);

      var surface = resources.surface;
      gl.useProgram(surface.program);
      gl.uniformMatrix4fv(surface.uniforms.uModel, false, model);
      gl.uniformMatrix4fv(surface.uniforms.uViewProjection, false, viewProjection);
      gl.uniform3fv(surface.uniforms.uCamera, camera);
      gl.uniform1f(surface.uniforms.uTime, elapsed);
      setAttributeCount(4);
      bindAttribute(0, surface.mesh.position, 3);
      bindAttribute(1, surface.mesh.normal, 3);
      bindAttribute(2, surface.mesh.uv, 2);
      bindAttribute(3, surface.mesh.layer, 1);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, surface.mesh.index);
      gl.drawElements(gl.TRIANGLES, surface.mesh.count, gl.UNSIGNED_SHORT, 0);

      var network = resources.network;
      gl.useProgram(network.program);
      gl.uniformMatrix4fv(network.uniforms.uModel, false, model);
      gl.uniformMatrix4fv(network.uniforms.uViewProjection, false, viewProjection);
      gl.uniform1f(network.uniforms.uTime, elapsed);
      setAttributeCount(2);
      bindAttribute(0, network.mesh.position, 3);
      bindAttribute(1, network.mesh.info, 3);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE);
      gl.depthMask(false);
      gl.drawArrays(gl.LINES, 0, network.mesh.count);

      updateParticles();
      var particles = resources.particles;
      gl.useProgram(particles.program);
      gl.uniformMatrix4fv(particles.uniforms.uModel, false, model);
      gl.uniformMatrix4fv(particles.uniforms.uViewProjection, false, viewProjection);
      gl.uniform1f(particles.uniforms.uPixelRatio, pixelRatio);
      gl.uniform1f(particles.uniforms.uTime, elapsed);
      setAttributeCount(2);
      bindAttribute(0, particles.mesh.position, 3);
      bindAttribute(1, particles.mesh.size, 1);
      gl.drawArrays(gl.POINTS, 0, particles.mesh.count);
      gl.depthMask(true);
      gl.disable(gl.BLEND);
    }

    function resize() {
      if (!gl || failed || contextLost) return;
      var rect = canvas.getBoundingClientRect();
      var width = Math.round(rect.width);
      var height = Math.round(rect.height);
      pixelRatio = Math.min(window.devicePixelRatio || 1, 2);
      if (width < 1 || height < 1) {
        canvas.width = 1;
        canvas.height = 1;
        return;
      }
      var displayWidth = Math.max(1, Math.round(width * pixelRatio));
      var displayHeight = Math.max(1, Math.round(height * pixelRatio));
      if (canvas.width !== displayWidth || canvas.height !== displayHeight) {
        canvas.width = displayWidth;
        canvas.height = displayHeight;
      }
      var aspect = width / height;
      var distance = 5.35 * Math.max(1, 1.02 / aspect);
      camera = [0, 0, distance];
      viewProjection = multiply(perspective(36 * Math.PI / 180, aspect, 0.1, 40), lookAt(camera, [0, 0, 0], [0, 1, 0]));
      if (!document.hidden && !landing.hidden) render();
    }

    function finishPointer(event) {
      if (activePointer === null || (event && event.pointerId !== activePointer)) return;
      if (canvas.hasPointerCapture && canvas.hasPointerCapture(activePointer)) canvas.releasePointerCapture(activePointer);
      activePointer = null;
      previousPointer = null;
      dragging = false;
      lastInteraction = performance.now();
      updateControls();
    }

    canvas.addEventListener('pointerdown', function (event) {
      if (failed || contextLost || activePointer !== null) return;
      if (event.pointerType === 'mouse' && event.button !== 0) return;
      activePointer = event.pointerId;
      previousPointer = [event.clientX, event.clientY];
      dragging = true;
      lastInteraction = performance.now();
      try { canvas.setPointerCapture(event.pointerId); } catch (ignore) { /* Capture is optional on older browsers. */ }
      setHint('正在旋转信息曲面');
      if (event.cancelable) event.preventDefault();
    });

    canvas.addEventListener('pointermove', function (event) {
      if (!dragging || event.pointerId !== activePointer || !previousPointer) return;
      var dx = event.clientX - previousPointer[0];
      var dy = event.clientY - previousPointer[1];
      yaw += dx * 0.007;
      pitch = Math.max(-1.12, Math.min(1.12, pitch + dy * 0.0055));
      previousPointer = [event.clientX, event.clientY];
      lastInteraction = performance.now();
      if (!canAnimate()) render();
      if (event.cancelable) event.preventDefault();
    });
    canvas.addEventListener('pointerup', finishPointer);
    canvas.addEventListener('pointercancel', finishPointer);
    canvas.addEventListener('lostpointercapture', finishPointer);

    canvas.addEventListener('keydown', function (event) {
      if (failed || contextLost) return;
      var handled = true;
      if (event.key === 'ArrowLeft') yaw -= 0.09;
      else if (event.key === 'ArrowRight') yaw += 0.09;
      else if (event.key === 'ArrowUp') pitch = Math.max(-1.12, pitch - 0.075);
      else if (event.key === 'ArrowDown') pitch = Math.min(1.12, pitch + 0.075);
      else if (event.key === 'Home') {
        yaw = DEFAULT_YAW;
        pitch = DEFAULT_PITCH;
      } else handled = false;
      if (handled) {
        event.preventDefault();
        lastInteraction = performance.now();
        render();
      }
    });

    if (pauseButton) {
      pauseButton.addEventListener('click', function () {
        if (failed || contextLost || reducedMotion) return;
        paused = !paused;
        updateControls();
        updateLoop();
      });
    }

    if (resetButton) {
      resetButton.addEventListener('click', function () {
        if (failed || contextLost) return;
        yaw = DEFAULT_YAW;
        pitch = DEFAULT_PITCH;
        lastInteraction = performance.now();
        setHint(reducedMotion ? '已恢复默认视角 · 静态模式' : '已恢复默认视角');
        render();
      });
    }

    function onMotionChange(event) {
      reducedMotion = event.matches;
      updateControls();
      updateLoop();
    }
    if (motionQuery.addEventListener) motionQuery.addEventListener('change', onMotionChange);
    else if (motionQuery.addListener) motionQuery.addListener(onMotionChange);

    document.addEventListener('visibilitychange', updateLoop);
    window.addEventListener('hashchange', updateLoop);
    if (window.MutationObserver) {
      new MutationObserver(updateLoop).observe(landing, { attributes: true, attributeFilter: ['hidden'] });
    }

    canvas.addEventListener('webglcontextlost', function (event) {
      event.preventDefault();
      contextLost = true;
      resources = null;
      stopFrame();
      setHint('三维图形上下文已中断，正在等待浏览器恢复…');
      if (pauseButton) pauseButton.disabled = true;
    });

    canvas.addEventListener('webglcontextrestored', function () {
      try {
        setupResources();
        contextLost = false;
        failed = false;
        if (pauseButton) pauseButton.disabled = false;
        if (resetButton) resetButton.disabled = false;
        scene.removeAttribute('data-model-status');
        resize();
        updateControls();
        updateLoop();
      } catch (error) {
        showFailure(error.userMessage || '三维模型恢复失败，请刷新页面后重试。', error);
      }
    });

    try {
      var attributes = {
        alpha: true,
        antialias: true,
        depth: true,
        stencil: false,
        premultipliedAlpha: true,
        preserveDrawingBuffer: false,
        powerPreference: 'high-performance'
      };
      gl = canvas.getContext('webgl', attributes) || canvas.getContext('experimental-webgl', attributes);
      if (!gl) {
        showFailure('当前浏览器不支持 WebGL，无法显示三维信息曲面。请使用支持 WebGL 的浏览器并启用硬件加速。');
        return;
      }
      setupResources();
      updateControls();
      resize();
      if (window.ResizeObserver) {
        new ResizeObserver(resize).observe(scene);
        window.addEventListener('resize', resize);
      } else {
        window.addEventListener('resize', resize);
      }
      updateLoop();
    } catch (error) {
      showFailure(error.userMessage || '三维模型初始化失败，请确认浏览器已启用 WebGL 与硬件加速。', error);
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
  else start();
}());
