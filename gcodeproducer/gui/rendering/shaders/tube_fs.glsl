
#version 330 core
in vec3 gWorld;
in vec4 gColor;
in float gAcross;
out vec4 frag;

#include "clip.glsl"

void main() {
    if (clipped(gWorld)) discard;
    float a = gAcross;
    float nz = sqrt(max(0.0, 1.0 - a * a));
    float diff = 0.30 + 0.70 * nz;
    float spec = pow(nz, 28.0) * 0.22;
    frag = vec4(gColor.rgb * diff + vec3(spec), 1.0);
}
