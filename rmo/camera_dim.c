// Let the robot's camera slow its frame rate in a dim room.
//
//   camera_dim        print the setting: 1 it may slow down, 0 it may not
//   camera_dim 1      set it (or 0), and print what the camera then reports
//
// The setting is UVC's "auto-exposure priority". At 0, as the camera ships,
// it must keep 60 frames a second, so no frame is exposed for longer than a
// sixtieth of a second and a dim room comes out almost black. At 1 it may
// take longer over each frame (see the README, "Seeing").
//
// The daemon owns the camera's pictures; this only talks to its control
// interface. On this Mac that needs no admin rights (libusb is refused, with
// sudo too). The camera forgets the setting when it loses power, so
// rmo_chat/camera.py runs this each time the app starts.
//
// Build, in this folder (the program is not kept in git):
//   clang camera_dim.c -framework IOKit -framework CoreFoundation -o camera_dim

#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOCFPlugIn.h>
#include <IOKit/IOKitLib.h>
#include <IOKit/usb/IOUSBLib.h>
#include <stdio.h>
#include <string.h>

enum {
    VENDOR = 0x38FB, PRODUCT = 0x1002,  // the Reachy Mini Lite's camera
    VIDEO = 14, CONTROL = 1,            // USB class and subclass of a camera's control interface
    TERMINAL = 1,                       // the camera's own id for its sensor, from its USB description
    AE_PRIORITY = 0x03,                 // UVC: CT_AE_PRIORITY_CONTROL, one byte
    SET_CUR = 0x01, GET_CUR = 0x81,
};

static long number(io_service_t service, CFStringRef key) {
    long value = -1;
    CFTypeRef found = IORegistryEntrySearchCFProperty(service, kIOServicePlane, key, NULL,
                                                      kIORegistryIterateRecursively | kIORegistryIterateParents);
    if (found && CFGetTypeID(found) == CFNumberGetTypeID()) CFNumberGetValue(found, kCFNumberLongType, &value);
    if (found) CFRelease(found);
    return value;
}

// The camera's control interface, or 0.
static io_service_t control_interface(void) {
    io_iterator_t all;
    if (IOServiceGetMatchingServices(kIOMainPortDefault, IOServiceMatching("IOUSBHostInterface"), &all) != KERN_SUCCESS)
        return 0;
    io_service_t one;
    while ((one = IOIteratorNext(all))) {
        if (number(one, CFSTR("idVendor")) == VENDOR && number(one, CFSTR("idProduct")) == PRODUCT &&
            number(one, CFSTR("bInterfaceClass")) == VIDEO && number(one, CFSTR("bInterfaceSubClass")) == CONTROL)
            break;
        IOObjectRelease(one);
    }
    IOObjectRelease(all);
    return one;
}

int main(int argc, char **argv) {
    int set = argc == 2 && (!strcmp(argv[1], "0") || !strcmp(argv[1], "1"));
    if (argc > 2 || (argc == 2 && !set)) {
        fprintf(stderr, "usage: camera_dim [0|1]\n");
        return 2;
    }
    io_service_t service = control_interface();
    if (!service) {
        fprintf(stderr, "the robot's camera isn't on USB\n");
        return 1;
    }
    UInt8 number_of_interface = (UInt8)number(service, CFSTR("bInterfaceNumber"));
    IOCFPlugInInterface **plugin = NULL;
    IOUSBInterfaceInterface190 **camera = NULL;
    SInt32 score;
    kern_return_t result = IOCreatePlugInInterfaceForService(service, kIOUSBInterfaceUserClientTypeID,
                                                             kIOCFPlugInInterfaceID, &plugin, &score);
    IOObjectRelease(service);
    if (result == KERN_SUCCESS && plugin) {
        result = (*plugin)->QueryInterface(plugin, CFUUIDGetUUIDBytes(kIOUSBInterfaceInterfaceID190), (LPVOID *)&camera);
        (*plugin)->Release(plugin);
    }
    if (!camera) {
        fprintf(stderr, "couldn't reach the camera's control interface (0x%x)\n", result);
        return 1;
    }
    UInt8 value = set ? argv[1][0] - '0' : 0;
    IOUSBDevRequest request = {.wValue = AE_PRIORITY << 8, .wIndex = (TERMINAL << 8) | number_of_interface,
                               .wLength = 1, .pData = &value};
    result = KERN_SUCCESS;
    if (set) {
        request.bmRequestType = 0x21;  // to the interface, a class request
        request.bRequest = SET_CUR;
        result = (*camera)->ControlRequest(camera, 0, &request);
    }
    if (result == KERN_SUCCESS) {  // read it back: what is printed is what the camera says, not what it was sent
        request.bmRequestType = 0xA1;  // the same, from the interface
        request.bRequest = GET_CUR;
        request.wLenDone = 0;
        result = (*camera)->ControlRequest(camera, 0, &request);
        if (result == KERN_SUCCESS && request.wLenDone != 1) result = kIOReturnUnderrun;
    }
    (*camera)->Release(camera);
    if (result != KERN_SUCCESS) {
        fprintf(stderr, "the camera refused (0x%x)\n", result);
        return 1;
    }
    printf("%d\n", value);
    return 0;
}
