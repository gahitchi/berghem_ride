// SPDX-License-Identifier: GPL-3.0-only
#include "jolt_world.hpp"
#include "fixture_geometry.hpp"
#include "godot_mesh_bridge.hpp"
#include "godot_rig_bridge.hpp"
#include "godot_collection_bridge.hpp"
#include "godot_baseline_bridge.hpp"
#include <godot_cpp/classes/ref_counted.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/godot.hpp>
#include <godot_cpp/variant/utility_functions.hpp>
#include <godot_cpp/variant/vector3.hpp>
using namespace godot;
class BRPhysicsFixture : public RefCounted {
    GDCLASS(BRPhysicsFixture,RefCounted)
    br::JoltWorld world{br::fixture::tick_rate};
protected:
    static void _bind_methods(){
        ClassDB::bind_method(D_METHOD("step_ticks","count"),&BRPhysicsFixture::step_ticks);
        ClassDB::bind_method(D_METHOD("position"),&BRPhysicsFixture::position);
        ClassDB::bind_method(D_METHOD("tick"),&BRPhysicsFixture::tick);
        ClassDB::bind_method(D_METHOD("velocity"),&BRPhysicsFixture::velocity);
        ClassDB::bind_method(D_METHOD("floor_size"),&BRPhysicsFixture::floor_size);
        ClassDB::bind_method(D_METHOD("floor_center"),&BRPhysicsFixture::floor_center);
        ClassDB::bind_method(D_METHOD("sphere_radius"),&BRPhysicsFixture::sphere_radius);
        ClassDB::bind_method(D_METHOD("tick_rate"),&BRPhysicsFixture::tick_rate);
    }
public:
    bool step_ticks(int count){
        if(count<0||count>2400)return false;
        try{
            for(int i=0;i<count;++i)world.step({.tick=world.snapshot().tick});
            return true;
        }catch(const std::exception&){UtilityFunctions::push_error("Native Jolt step failed");return false;}
    }
    Vector3 position() const {auto p=world.snapshot().position;return Vector3(p.x,p.y,p.z);}
    Vector3 velocity() const {auto p=world.snapshot().velocity;return Vector3(p.x,p.y,p.z);}
    Vector3 floor_size() const {auto p=br::fixture::floor_half_extent;return Vector3(2*p.x,2*p.y,2*p.z);}
    Vector3 floor_center() const {auto p=br::fixture::floor_center;return Vector3(p.x,p.y,p.z);}
    double sphere_radius() const {return br::fixture::sphere_radius;}
    int64_t tick_rate() const {return br::fixture::tick_rate;}
    int64_t tick() const{return static_cast<int64_t>(world.snapshot().tick);}
};
void initialize(ModuleInitializationLevel level){
    if(level==MODULE_INITIALIZATION_LEVEL_SCENE){ClassDB::register_class<BRPhysicsFixture>();ClassDB::register_class<br::BRDiagnosticMesh>();ClassDB::register_class<br::BRSyntheticRig>();ClassDB::register_class<br::BRDiagnosticCollection>();ClassDB::register_class<br::BRJoltBike>();}
}
void terminate(ModuleInitializationLevel){}
extern "C" GDExtensionBool GDE_EXPORT br_library_init(
    GDExtensionInterfaceGetProcAddress address,GDExtensionClassLibraryPtr library,GDExtensionInitialization* init){
    GDExtensionBinding::InitObject obj(address,library,init);
    obj.register_initializer(initialize);
    obj.register_terminator(terminate);
    obj.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SCENE);
    return obj.init();
}
