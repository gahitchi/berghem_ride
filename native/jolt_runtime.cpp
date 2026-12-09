// SPDX-License-Identifier: GPL-3.0-only
#include <Jolt/Jolt.h>
#include <Jolt/RegisterTypes.h>
#include <Jolt/Core/Factory.h>
#include "jolt_runtime.hpp"
namespace {
struct Runtime {
    Runtime(){JPH::RegisterDefaultAllocator();JPH::Factory::sInstance=new JPH::Factory();JPH::RegisterTypes();}
    ~Runtime(){JPH::UnregisterTypes();delete JPH::Factory::sInstance;JPH::Factory::sInstance=nullptr;}
};
}
namespace br {void ensure_jolt_runtime(){static Runtime instance;}}
