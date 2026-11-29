
#version 330 core
in vec3 vWorld;
in vec4 vColor;
in float vHidden;
uniform float uAlpha;
out vec4 frag;

#include "clip.glsl"

void main() {
    if (vHidden > 0.5 || clipped(vWorld)) discard;
    frag = vec4(vColor.rgb, uAlpha);
}
