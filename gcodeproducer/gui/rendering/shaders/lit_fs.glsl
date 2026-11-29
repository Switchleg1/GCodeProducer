
#version 330 core
in vec3 vWorld;
uniform vec4 uColor;
uniform vec3 uEye;
uniform vec3 uViewDir;
uniform int uOrtho;
out vec4 frag;
void main() {
    vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
    vec3 V = (uOrtho == 1) ? -uViewDir : normalize(uEye - vWorld);
    float facing = abs(dot(n, V));
    frag = vec4(uColor.rgb * (0.35 + 0.65 * facing), uColor.a);
}
