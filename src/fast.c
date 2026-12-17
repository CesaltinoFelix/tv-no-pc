#include <jni.h>
#include <string.h>
#include <stdint.h>
#include <android/hardware_buffer.h>
#include <android/hardware_buffer_jni.h>

JNIEXPORT jint JNICALL Java_Cap_read(JNIEnv *env, jclass cls, jobject hb, jobject dst) {
    AHardwareBuffer *b = AHardwareBuffer_fromHardwareBuffer(env, hb);
    if (!b) return -1;
    AHardwareBuffer_Desc d;
    AHardwareBuffer_describe(b, &d);
    uint8_t *out = (uint8_t *) (*env)->GetDirectBufferAddress(env, dst);
    jlong cap = (*env)->GetDirectBufferCapacity(env, dst);
    if (!out || cap < (jlong) d.width * d.height * 4) return -2;
    void *p = NULL;
    int r = AHardwareBuffer_lock(b, AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN, -1, NULL, &p);
    if (r != 0 || !p) return -100 + r;
    const uint8_t *src = (const uint8_t *) p;
    size_t row = (size_t) d.width * 4;
    size_t stride = (size_t) d.stride * 4;
    if (stride == row) {
        memcpy(out, src, row * d.height);
    } else {
        for (uint32_t y = 0; y < d.height; y++) memcpy(out + y * row, src + y * stride, row);
    }
    AHardwareBuffer_unlock(b, NULL);
    return (jint) d.format;
}
