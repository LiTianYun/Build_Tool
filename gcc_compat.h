/* GCC 兼容层: Keil/HC32 工程用 GCC 编译所需的适配定义
 * 通过 -include 在每个源文件之前强制加载
 *
 * 策略:
 *   1. 定义 __CC_ARM → hc32_common.h 走 ARMCC 分支 (获得 __WEAKDEF 等)
 *   2. 抢在 cmsis_compiler.h 之前 #include cmsis_gcc.h (获得 GCC CMSIS 定义)
 *   3. 预定义 __CMSIS_ARMCC_H 阻止 cmsis_armcc.h 加载 (include guard)
 */
#ifndef __CC_ARM
#define __CC_ARM
#endif

#include <stdint.h>
/* 预加载 GCC 版 CMSIS 定义 */
#include "cmsis_gcc.h"

/* 阻止 cmsis_compiler.h → cmsis_armcc.h 加载 */
#define __CMSIS_ARMCC_H

/* uCOS-II CPU 临界区函数 (原在 os_cpu_a.asm, ARMCC 汇编) */
static __inline unsigned int OS_CPU_SR_Save(void) {
    unsigned int primask;
    __asm volatile ("mrs %0, primask" : "=r" (primask));
    __disable_irq();
    return primask;
}
static __inline void OS_CPU_SR_Restore(unsigned int sr) {
    __asm volatile ("msr primask, %0" :: "r" (sr));
}
