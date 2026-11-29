
uniform int uClipOn;
uniform vec4 uClip;
uniform float uSlab;
bool clipped(vec3 w) {
    if (uClipOn == 0) return false;
    float d = dot(uClip.xyz, w) - uClip.w;
    if (uSlab > 0.0) return abs(d) > uSlab * 0.5;
    return d > 0.0;
}
