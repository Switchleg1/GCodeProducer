
#version 330 core
in vec3 vWorld;
in vec4 vColor;
in float vHidden;
uniform int uNoClip;
out vec4 frag;

#include "clip.glsl"

void main() {
    if (vHidden > 0.5) discard;
    if (uNoClip == 0 && clipped(vWorld)) discard;
    vec2 c = gl_PointCoord * 2.0 - 1.0;
    float r = dot(c, c);
    if (r > 1.0) discard;
    frag = vec4(vColor.rgb * (1.0 - 0.35 * r), 1.0);
}
