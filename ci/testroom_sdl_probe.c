/* testroom_sdl_probe.c — bounded SDL window/context/present probe (Pono F-10).
 *
 *   testroom_sdl_probe gl|gles|vk
 *
 * Creates a real SDL window on the current display (Xvfb or a real session),
 * creates the API context through SDL's normal path (no forced SDL video
 * driver), prints the video driver, API/provider/vendor/renderer/version and
 * swaps/presents real frames. ldd/readelf only prove the libraries resolve;
 * this probe proves the provider is discovered and a surface is created and
 * presented. Exit 0 on success, 1 with a "probe fail:" line otherwise.
 */
#include <SDL.h>
#include <EGL/egl.h>
#include <vulkan/vulkan.h>
#include <SDL_vulkan.h>   /* SDL >= 2.0.16 keeps the Vulkan entry points out of SDL.h */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#if defined(__GNUC__) && !defined(__unused)
#define UNUSED __attribute__((unused))
#endif

typedef const unsigned char *(*GetStringFn)(unsigned int);
typedef void (*ClearFn)(unsigned int);
typedef unsigned int (*GetErrorFn)(void);

static int run_gl(int gles)
{
    if (SDL_Init(SDL_INIT_VIDEO) != 0) {
        printf("probe fail: SDL_Init: %s\n", SDL_GetError());
        return 1;
    }
    SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, 1);
    SDL_GL_SetAttribute(SDL_GL_RED_SIZE, 8);
    SDL_GL_SetAttribute(SDL_GL_GREEN_SIZE, 8);
    SDL_GL_SetAttribute(SDL_GL_BLUE_SIZE, 8);
    SDL_GL_SetAttribute(SDL_GL_DEPTH_SIZE, 24);
    if (gles) {
        SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_ES);
        SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
        SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 0);
#ifdef SDL_GL_CONTEXT_EGL
        SDL_GL_SetAttribute(SDL_GL_CONTEXT_EGL, 1);
#endif
    } else {
        SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_CORE);
        SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
        SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 3);
    }
    SDL_Window *win = SDL_CreateWindow("testroom-sdl-probe", SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED,
                                       256, 256, SDL_WINDOW_OPENGL | SDL_WINDOW_SHOWN);
    if (!win) {
        printf("probe fail: SDL_CreateWindow: %s\n", SDL_GetError());
        return 1;
    }
    SDL_GLContext ctx = SDL_GL_CreateContext(win);
    if (!ctx) {
        printf("probe fail: SDL_GL_CreateContext: %s\n", SDL_GetError());
        return 1;
    }
    SDL_GL_MakeCurrent(win, ctx);
    GetStringFn getstr = (GetStringFn)SDL_GL_GetProcAddress("glGetString");
    ClearFn clear = (ClearFn)SDL_GL_GetProcAddress("glClear");
    GetErrorFn geterr = (GetErrorFn)SDL_GL_GetProcAddress("glGetError");
    const char *vendor = "?", *renderer = "?", *version = "?", *glsl = "?";
    if (getstr) {
        const unsigned char *v;
        if ((v = getstr(0x1F00))) vendor = (const char *)v;
        if ((v = getstr(0x1F01))) renderer = (const char *)v;
        if ((v = getstr(0x1F02))) version = (const char *)v;
        if ((v = getstr(0x8B8C))) glsl = (const char *)v;
    }
    const char *egl_vendor = "-";
    if (gles) {
        EGLDisplay dpy = eglGetCurrentDisplay();
        const char *s = dpy != EGL_NO_DISPLAY ? eglQueryString(dpy, EGL_VENDOR) : NULL;
        if (s) egl_vendor = s;
    }
    int presents = 0;
    if (clear) clear(0x4000); /* GL_COLOR_BUFFER_BIT */
    unsigned int e1 = geterr ? geterr() : 0;
    for (int i = 0; i < 3; i++) {
        if (clear) clear(0x4000);
        SDL_GL_SwapWindow(win);
        presents++;
    }
    unsigned int e2 = geterr ? geterr() : 1;
    printf("probe mode=%s video_driver=%s api=%s vendor=\"%s\" renderer=\"%s\" version=\"%s\" glsl=\"%s\" egl_vendor=\"%s\" presents=%d gl_error=%u %s\n",
           gles ? "gles" : "gl", SDL_GetCurrentVideoDriver(), gles ? "OpenGL ES" : "OpenGL",
           vendor, renderer, version, glsl, egl_vendor, presents, (e1 | e2),
           (e1 | e2) ? "FAIL" : "ok");
    SDL_GL_DeleteContext(ctx);
    SDL_DestroyWindow(win);
    SDL_Quit();
    return (e1 | e2) ? 1 : 0;
}

static int run_vk(void)
{
    if (SDL_Init(SDL_INIT_VIDEO) != 0) {
        printf("probe fail: SDL_Init: %s\n", SDL_GetError());
        return 1;
    }
    SDL_Window *win = SDL_CreateWindow("testroom-sdl-probe-vk", SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED,
                                       256, 256, SDL_WINDOW_VULKAN | SDL_WINDOW_SHOWN);
    if (!win) {
        printf("probe fail: SDL_CreateWindow(vulkan): %s\n", SDL_GetError());
        return 1;
    }
    unsigned int extcount = 0;
    if (!SDL_Vulkan_GetInstanceExtensions(win, &extcount, NULL) || extcount == 0) {
        printf("probe fail: SDL_Vulkan_GetInstanceExtensions: %s\n", SDL_GetError());
        return 1;
    }
    const char **ext = calloc(extcount, sizeof(char *));
    if (!ext || !SDL_Vulkan_GetInstanceExtensions(win, &extcount, ext)) {
        printf("probe fail: SDL_Vulkan_GetInstanceExtensions(list): %s\n", SDL_GetError());
        return 1;
    }
    VkApplicationInfo ai = {VK_STRUCTURE_TYPE_APPLICATION_INFO};
    ai.pApplicationName = "testroom-sdl-probe";
    ai.applicationVersion = 1;
    ai.apiVersion = VK_API_VERSION_1_1;
    VkInstanceCreateInfo ici = {VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    ici.pApplicationInfo = &ai;
    ici.enabledExtensionCount = extcount;
    ici.ppEnabledExtensionNames = ext;
    VkInstance inst = VK_NULL_HANDLE;
    VkResult vr = vkCreateInstance(&ici, NULL, &inst);
    if (vr != VK_SUCCESS) {
        printf("probe fail: vkCreateInstance=%d\n", (int)vr);
        return 1;
    }
    uint32_t ndev = 0;
    vkEnumeratePhysicalDevices(inst, &ndev, NULL);
    if (ndev == 0) {
        printf("probe fail: no Vulkan physical device\n");
        return 1;
    }
    VkPhysicalDevice *devs = calloc(ndev, sizeof(*devs));
    vkEnumeratePhysicalDevices(inst, &ndev, devs);
    VkPhysicalDevice pd = devs[0];
    VkPhysicalDeviceProperties props;
    vkGetPhysicalDeviceProperties(pd, &props);
    VkSurfaceKHR surf = VK_NULL_HANDLE;
    if (!SDL_Vulkan_CreateSurface(win, inst, &surf)) {
        printf("probe fail: SDL_Vulkan_CreateSurface: %s\n", SDL_GetError());
        return 1;
    }
    uint32_t nq = 0;
    vkGetPhysicalDeviceQueueFamilyProperties(pd, &nq, NULL);
    VkQueueFamilyProperties *qf = calloc(nq ? nq : 1, sizeof(*qf));
    vkGetPhysicalDeviceQueueFamilyProperties(pd, &nq, qf);
    uint32_t qfam = UINT32_MAX;
    for (uint32_t i = 0; i < nq; i++) {
        VkBool32 sup = VK_FALSE;
        vkGetPhysicalDeviceSurfaceSupportKHR(pd, i, surf, &sup);
        if ((qf[i].queueFlags & VK_QUEUE_GRAPHICS_BIT) && sup) {
            qfam = i;
            break;
        }
    }
    if (qfam == UINT32_MAX) {
        printf("probe fail: no graphics+present queue family\n");
        return 1;
    }
    float prio = 1.0f;
    VkDeviceQueueCreateInfo qci = {VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
    qci.queueFamilyIndex = qfam;
    qci.queueCount = 1;
    qci.pQueuePriorities = &prio;
    const char *devext = VK_KHR_SWAPCHAIN_EXTENSION_NAME;
    VkDeviceCreateInfo dci = {VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
    dci.queueCreateInfoCount = 1;
    dci.pQueueCreateInfos = &qci;
    dci.enabledExtensionCount = 1;
    dci.ppEnabledExtensionNames = &devext;
    VkDevice dev = VK_NULL_HANDLE;
    vr = vkCreateDevice(pd, &dci, NULL, &dev);
    if (vr != VK_SUCCESS) {
        printf("probe fail: vkCreateDevice=%d\n", (int)vr);
        return 1;
    }
    VkQueue queue = VK_NULL_HANDLE;
    vkGetDeviceQueue(dev, qfam, 0, &queue);
    VkSurfaceCapabilitiesKHR caps;
    vkGetPhysicalDeviceSurfaceCapabilitiesKHR(pd, surf, &caps);
    uint32_t nf = 0;
    vkGetPhysicalDeviceSurfaceFormatsKHR(pd, surf, &nf, NULL);
    VkSurfaceFormatKHR *fmts = calloc(nf ? nf : 1, sizeof(*fmts));
    if (nf) vkGetPhysicalDeviceSurfaceFormatsKHR(pd, surf, &nf, fmts);
    uint32_t np = 0;
    vkGetPhysicalDeviceSurfacePresentModesKHR(pd, surf, &np, NULL);
    VkPresentModeKHR *pms = calloc(np ? np : 1, sizeof(*pms));
    if (np) vkGetPhysicalDeviceSurfacePresentModesKHR(pd, surf, &np, pms);
    VkExtent2D extent = caps.currentExtent;
    if (extent.width == 0xFFFFFFFFu) {
        extent.width = 256;
        extent.height = 256;
    }
    VkSwapchainCreateInfoKHR sci = {VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR};
    sci.surface = surf;
    sci.minImageCount = caps.minImageCount + 1;
    if (caps.maxImageCount && sci.minImageCount > caps.maxImageCount) sci.minImageCount = caps.maxImageCount;
    sci.imageFormat = nf ? fmts[0].format : VK_FORMAT_B8G8R8A8_UNORM;
    sci.imageColorSpace = nf ? fmts[0].colorSpace : VK_COLOR_SPACE_SRGB_NONLINEAR_KHR;
    sci.imageExtent = extent;
    sci.imageArrayLayers = 1;
    sci.imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT;
    sci.imageSharingMode = VK_SHARING_MODE_EXCLUSIVE;
    sci.preTransform = caps.currentTransform;
    sci.compositeAlpha = VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR;
    sci.presentMode = np ? pms[0] : VK_PRESENT_MODE_FIFO_KHR;
    sci.clipped = VK_TRUE;
    VkSwapchainKHR sc = VK_NULL_HANDLE;
    vr = vkCreateSwapchainKHR(dev, &sci, NULL, &sc);
    if (vr != VK_SUCCESS) {
        printf("probe fail: vkCreateSwapchainKHR=%d\n", (int)vr);
        return 1;
    }
    int presents = 0;
    for (int i = 0; i < 2; i++) {
        uint32_t img = 0;
        vr = vkAcquireNextImageKHR(dev, sc, 1000000000ull, VK_NULL_HANDLE, VK_NULL_HANDLE, &img);
        if (vr != VK_SUCCESS && vr != VK_SUBOPTIMAL_KHR) {
            printf("probe fail: vkAcquireNextImageKHR=%d\n", (int)vr);
            return 1;
        }
        VkPresentInfoKHR pi = {VK_STRUCTURE_TYPE_PRESENT_INFO_KHR};
        pi.swapchainCount = 1;
        pi.pSwapchains = &sc;
        pi.pImageIndices = &img;
        vr = vkQueuePresentKHR(queue, &pi);
        if (vr != VK_SUCCESS && vr != VK_SUBOPTIMAL_KHR) {
            printf("probe fail: vkQueuePresentKHR=%d\n", (int)vr);
            return 1;
        }
        presents++;
    }
    printf("probe mode=vk video_driver=%s api=Vulkan device=\"%s\" api_version=%u.%u.%u driver_version=%u vendor_id=%04x device_id=%04x formats=%u present_modes=%u presents=%d ok\n",
           SDL_GetCurrentVideoDriver(), props.deviceName,
           VK_VERSION_MAJOR(props.apiVersion), VK_VERSION_MINOR(props.apiVersion), VK_VERSION_PATCH(props.apiVersion),
           props.driverVersion, props.vendorID, props.deviceID, nf, np, presents);
    vkDeviceWaitIdle(dev);
    vkDestroySwapchainKHR(dev, sc, NULL);
    vkDestroyDevice(dev, NULL);
    vkDestroySurfaceKHR(inst, surf, NULL);
    vkDestroyInstance(inst, NULL);
    SDL_DestroyWindow(win);
    SDL_Quit();
    return 0;
}

int main(int argc, char **argv)
{
    const char *mode = argc > 1 ? argv[1] : "";
    if (!strcmp(mode, "gl")) return run_gl(0);
    if (!strcmp(mode, "gles")) return run_gl(1);
    if (!strcmp(mode, "vk")) return run_vk();
    printf("usage: testroom_sdl_probe gl|gles|vk\n");
    return 2;
}
