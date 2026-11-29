
#version 330 core
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec2 aInfo;   // line index, layer
layout(location = 2) in vec4 aColor;  // alpha = visible
uniform mat4 uMVP;
uniform float uCursor;
uniform float uSel;
uniform float uLayerMin;
uniform float uLayerMax;
uniform int uDim;
uniform int uNoFilter;
uniform float uPointSize;
out vec3 vWorld;
out vec4 vColor;
out float vHidden;
void main() {
    vWorld = aPos;
    float h = 0.0;
    vec3 c = aColor.rgb;
    if (uNoFilter == 0) {
        if (aColor.a < 0.5) h = 1.0;
        if (aInfo.x > uCursor + 0.5) h = 1.0;
        if (aInfo.y < uLayerMin - 0.5 || aInfo.y > uLayerMax + 0.5) h = 1.0;
        if (uDim == 1 && aInfo.y < uLayerMax - 0.5) c *= 0.35;
        if (abs(aInfo.x - uCursor) < 0.5) c = vec3(1.0, 1.0, 1.0);
        if (abs(aInfo.x - uSel) < 0.5) c = vec3(0.0, 1.0, 1.0);
    }
    vColor = vec4(c, 1.0);
    vHidden = h;
    gl_PointSize = uPointSize;
    gl_Position = uMVP * vec4(aPos, 1.0);
}
