
#version 330 core
layout(lines) in;
layout(triangle_strip, max_vertices = 4) out;
in vec3 vWorld[];
in vec4 vColor[];
in float vHidden[];
uniform mat4 uMVP;
uniform vec3 uEye;
uniform vec3 uViewDir;
uniform int uOrtho;
uniform float uHalfW;
out vec3 gWorld;
out vec4 gColor;
out float gAcross;
void emitv(vec3 p, float a, vec4 c) {
    gWorld = p; gColor = c; gAcross = a;
    gl_Position = uMVP * vec4(p, 1.0);
    EmitVertex();
}
void main() {
    if (vHidden[0] > 0.5 || vHidden[1] > 0.5) return;
    vec3 p0 = vWorld[0];
    vec3 p1 = vWorld[1];
    vec3 d = p1 - p0;
    float len = length(d);
    if (len < 1e-6) return;
    d /= len;
    vec3 toEye = (uOrtho == 1) ? -uViewDir : normalize(uEye - 0.5 * (p0 + p1));
    vec3 s = cross(d, toEye);
    if (length(s) < 1e-5) {
        s = cross(d, vec3(0.0, 0.0, 1.0));
        if (length(s) < 1e-5) s = vec3(1.0, 0.0, 0.0);
    }
    s = normalize(s) * uHalfW;
    vec3 e = d * uHalfW * 0.6;
    emitv(p0 - e - s, -1.0, vColor[0]);
    emitv(p0 - e + s,  1.0, vColor[0]);
    emitv(p1 + e - s, -1.0, vColor[1]);
    emitv(p1 + e + s,  1.0, vColor[1]);
    EndPrimitive();
}
