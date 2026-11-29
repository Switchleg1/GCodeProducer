
#version 330 core
layout(location = 0) in vec3 aPos;
uniform mat4 uMVP;
uniform vec3 uOffset;
out vec3 vWorld;
void main() {
    vWorld = aPos + uOffset;
    gl_Position = uMVP * vec4(vWorld, 1.0);
}
