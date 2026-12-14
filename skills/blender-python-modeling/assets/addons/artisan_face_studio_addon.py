"""Blender sidebar for face-shape sliders carried by a Face Studio rig."""

bl_info = {
    "name": "Face Studio",
    "author": "归灯镇",
    "version": (1, 4, 1),
    "blender": (4, 3, 0),
    "location": "3D View > Sidebar > 脸部",
    "description": "Edit and save localized face proportions",
    "category": "Rigging",
}

import json
import math
from pathlib import Path

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy_extras.io_utils import ExportHelper, ImportHelper

LAYOUT = "face_studio_layout"
SECTIONS = (("shape","脸型","额头、太阳穴、颧颊、下颌和下巴"),("eyes","眼眉","眼球、眼睑和眉弓"),
            ("nose","鼻子","鼻梁、鼻尖和鼻翼"),("mouth","嘴唇","嘴唇及嘴角"))
PARTS = (("brow_l","左眉","角色的左眉"),("brow_r","右眉","角色的右眉"),
         ("eye_l","左眼","角色的左眼"),("eye_r","右眼","角色的右眼"),
         ("nose","鼻子","鼻梁、鼻尖与鼻翼整体"),("mouth","嘴","双唇和嘴角整体"),
         ("shared","联动","双眼、双眉与嘴唇的共同定位参数"))


def editable_rig(context):
    active=context.active_object
    if active and active.type=="ARMATURE" and LAYOUT in active:
        return active
    candidates=[obj for obj in context.scene.objects if obj.type=="ARMATURE" and LAYOUT in obj]
    return candidates[0] if len(candidates)==1 else None


def layout(rig):
    return json.loads(rig[LAYOUT])


def set_values(rig, values, context):
    for key,value in values.items():
        rig["face_"+key]=value
    rig.update_tag()
    context.view_layer.update()


def current_values(rig):
    return {key:float(rig["face_"+key]) for key,_,_,_ in layout(rig)["sliders"]}


def stage_rows(config,stage,group=""):
    parts=config.get("placement_controls",{})
    placement={key for keys in parts.values() for key in keys}
    if stage=="placement":
        selected=set(parts.get(group,[])) if group else placement
        return [row for row in config["sliders"] if row[0] in selected]
    return [row for row in config["sliders"] if (not group or row[1]==group)
            and (stage!="detail" or row[0] not in placement)]


def validated_values(rig, preset):
    config=layout(rig)
    if not isinstance(preset,dict) or preset.get("schema_version")!=1:
        raise ValueError("预设与当前脸部布局不匹配")
    data=preset.get("values")
    defaults=current_values(rig)
    if not isinstance(data,dict):
        raise ValueError("预设缺少滑杆值或包含未知滑杆")
    if any(type(n) not in (int,float) or not -1<=n<=1 or not math.isfinite(n) for n in data.values()):
        raise ValueError("预设滑杆值必须是 -1 到 1 的有限数")
    if preset.get("layout")!=config["id"]:
        migrations=config.get("preset_migrations",{})
        migration=migrations.get(preset.get("layout")) if isinstance(preset.get("layout"),str) else None
        migration=migration or config.get("previous_layout")
        if not migration or preset.get("layout")!=migration["id"]:
            raise ValueError("预设与当前脸部布局不匹配")
        if data.keys()!=set(migration["keys"]):
            raise ValueError("预设缺少滑杆值或包含未知滑杆")
        converted={key:data.get(key,0.) for key in defaults}
        for key,terms in migration.get("mix",{}).items():
            converted[key]=min(1.,max(-1.,sum(data.get(source,0.)*weight
                                            for source,weight in terms.items())))
        data=converted
    if data.keys()!=defaults.keys():
        raise ValueError("预设缺少滑杆值或包含未知滑杆")
    return {key:float(value) for key,value in data.items()}


LID_CONTROLS = (
    ("upper_arc", "上睑中央弧度", "正值提高上睑中央，固定两端"),
    ("lower_arc", "下睑中央弧度", "正值抬高下睑中央，固定两端"),
    ("upper_inner", "上睑内侧弧度", "正值抬高上睑靠鼻侧的弧段"),
    ("upper_outer", "上睑外侧弧度", "正值抬高上睑靠耳侧的弧段"),
    ("lower_inner", "下睑内侧弧度", "正值抬高下睑靠鼻侧的弧段"),
    ("lower_outer", "下睑外侧弧度", "正值抬高下睑靠耳侧的弧段"),
    ("inner_width", "内眼角横向", "正值向鼻侧延伸内眼角"),
    ("outer_width", "外眼角横向", "正值向耳侧延伸外眼角"),
    ("tilt", "眼裂倾角", "正值抬高外侧并降低内侧"),
)
LID_BANKS = (
    ("both", "双眼", "调两眼同一部位"),
    ("l", "左眼", "叠加角色左眼的修正"),
    ("r", "右眼", "叠加角色右眼的修正"),
)


def eye_meshes(context, rig):
    """Find the uniquely bound facial mesh with child globes named by side."""
    found = []
    for body in context.scene.objects:
        if body.type != "MESH" or not any(
            mod.type == "ARMATURE" and mod.object == rig for mod in body.modifiers
        ):
            continue
        eyes = {side: [obj for obj in body.children if obj.type == "MESH"
                       and obj.name.endswith("." + side)] for side in ("L", "R")}
        if all(len(items) == 1 for items in eyes.values()):
            found.append((body, {side: items[0] for side, items in eyes.items()}))
    if len(found) != 1:
        raise ValueError("需要唯一的 Face Studio 蒙皮网格及其 .L、.R 眼球子物体")
    return found[0]


def landmark_samples(context, rig, body, eyes):
    import numpy as np
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector

    space = rig.matrix_world.inverted()
    depsgraph = context.evaluated_depsgraph_get()

    def surface(obj):
        posed = obj.evaluated_get(depsgraph)
        matrix = space @ posed.matrix_world
        vertices = [matrix @ v.co for v in posed.data.vertices]
        polygons = [tuple(p.vertices) for p in posed.data.polygons]
        return np.asarray(vertices), BVHTree.FromPolygons(vertices, polygons)

    _, skin = surface(body)
    guides = {}
    for side, eye in eyes.items():
        vertices, globe = surface(eye)
        low, high = vertices.min(axis=0), vertices.max(axis=0)
        center, radius = (low+high)/2, (high-low)/2
        if np.min(radius) <= 1e-6:
            raise ValueError(f"{side} 眼球尺寸不足，无法采样")
        columns = []
        forward = Vector((0,1,0))
        front = float(low[1]-radius[1]*3)
        limit = float(radius[1]*6)
        for x in np.linspace(low[0], high[0], 49):
            seen = []
            for z in np.linspace(low[2], high[2], 43):
                origin = Vector((x,front,z))
                distance = globe.ray_cast(origin,forward,limit)[3]
                if distance is None:
                    continue
                skin_distance = skin.ray_cast(origin,forward,limit)[3]
                if skin_distance is None or distance < skin_distance:
                    seen.append(z)
            if len(seen) > 1:
                columns.append((x, min(seen), max(seen)))
        if len(columns) < 10:
            raise ValueError(f"{side} 眼裂采样不足，检查正面轴向、眼睑和眼球的重叠")
        guides[side] = center, radius, np.asarray(columns)
    return guides


def lid_fields(coords, guide, outward):
    """Smooth offsets in the rig's X/Z plane with ellipsoid contact correction."""
    import numpy as np

    def smooth(t):
        t = np.clip(t, 0., 1.)
        return t*t*(3.-2.*t)

    center,radius,curve=guide
    x,y,z=coords.T
    low_x,high_x=curve[0,0],curve[-1,0]
    width=high_x-low_x
    height=float(np.percentile(curve[:,2]-curve[:,1],85))
    u=outward*(x-(low_x+high_x)/2)/(width/2)
    low_z=np.interp(x,curve[:,0],curve[:,1])
    high_z=np.interp(x,curve[:,0],curve[:,2])
    axis=(low_z+high_z)/2
    local_height=np.maximum(high_z-low_z,height*.30)
    upper=smooth(.5+(z-axis)/(local_height*.82))
    lower=1-upper
    pad=np.maximum(np.maximum(low_z-z,z-high_z),0)
    support=(1-smooth((abs(u)-1.10)/.66))*(1-smooth((pad-height*.14)/(height*1.60)))
    support*=smooth((center[1]-y-radius[1]*.12)/(radius[1]*.60))
    arch=np.maximum(0.,1-u*u)**1.5
    inner=np.exp(-((u+.54)/.32)**2)*arch
    outer=np.exp(-((u-.54)/.32)**2)*arch
    vertical=height*.21
    x_amp=width*.075
    zero=np.zeros_like(x)
    fields={
        "upper_arc":(zero,vertical*upper*arch), "lower_arc":(zero,vertical*lower*arch),
        "upper_inner":(zero,vertical*1.55*upper*inner), "upper_outer":(zero,vertical*1.55*upper*outer),
        "lower_inner":(zero,vertical*1.55*lower*inner), "lower_outer":(zero,vertical*1.55*lower*outer),
        "inner_width":(-outward*x_amp*np.exp(-((u+.92)/.38)**2),zero),
        "outer_width":(outward*x_amp*np.exp(-((u-.92)/.38)**2),zero),
        "tilt":(zero,height*.21*np.clip(u,-1.,1.)),
    }
    return {key:(dx*support,dz*support) for key,(dx,dz) in fields.items()}


def lid_contact_offset(coords,guide,dx,dz):
    import numpy as np

    center,radius,_=guide
    x,y,z=(coords-center).T
    before=(x/radius[0])**2+(z/radius[2])**2
    after=((x+dx)/radius[0])**2+((z+dz)/radius[2])**2
    old_y=-radius[1]*np.sqrt(np.clip(1-before,0,1))
    new_y=-radius[1]*np.sqrt(np.clip(1-after,0,1))
    proximity=np.clip(1-abs(y-old_y)/(radius[1]*.45),0,1)
    tangent=np.clip((.98-np.maximum(before,after))/.29,0,1)
    return np.clip((new_y-old_y)*proximity*tangent,-radius[1]*.10,radius[1]*.10)


def add_eye_detail(context, rig):
    """Upgrade a compatible Face Studio rig and keep its previous preset replayable."""
    import numpy as np

    config=layout(rig)
    if config.get("lid_detail"):
        return False
    body,eyes=eye_meshes(context,rig)
    if body.data.users!=1:
        raise ValueError("先让脸部网格使用单用户数据，再添加眼形控件")
    keys = body.data.shape_keys
    if keys is not None and not keys.use_relative:
        raise ValueError("当前网格使用绝对形态键，无法添加相对眼形控件。请保留原动画，在兼容副本中操作。")
    old=current_values(rig)
    set_values(rig,dict.fromkeys(old,0.),context)
    try:
        guides=landmark_samples(context,rig,body,eyes)
        matrix=rig.matrix_world.inverted() @ body.matrix_world
        basis=np.asarray([tuple(v.co) for v in body.data.vertices])
        coords=np.asarray([tuple(matrix@v.co) for v in body.data.vertices])
        inverse=np.asarray(matrix.to_3x3().inverted())
        left_x,right_x=guides["L"][0][0],guides["R"][0][0]
        if abs(left_x-right_x)<max(guides["L"][1][0],guides["R"][1][0]):
            raise ValueError("两眼的正面横向间距不足，检查骨架朝向")
        middle=(left_x+right_x)/2
        offsets=[]
        for side,guide in guides.items():
            outward=1 if guide[0][0]>middle else -1
            for key,(dx,dz) in lid_fields(coords,guide,outward).items():
                for direction in (-1,1):
                    x,z=direction*dx,direction*dz
                    y=lid_contact_offset(coords,guide,x,z)
                    data=(basis+np.column_stack((x,y,z))@inverse.T).astype(np.float32)
                    offsets.append((side.lower(),key,direction,data))
    finally:
        set_values(rig,old,context)

    key_names=[f"LidDetail.{side}.{key}.{direction:+d}"
               for side,key,direction,_ in offsets]
    if body.data.shape_keys and any(n in body.data.shape_keys.key_blocks for n in key_names):
        raise ValueError("已有同名眼睑形态键，检查该资产的绑定")
    banks={}
    for bank, _, _ in LID_BANKS:
        banks[bank]=[]
        for key,label,hint in LID_CONTROLS:
            control=f"lid_{bank}_{key}"
            if "face_"+control in rig:
                raise ValueError(f"已有同名眼形属性 {control}")
            banks[bank].append(control)

    made=[]
    added=[]
    try:
        if body.data.shape_keys is None:
            made.append(body.shape_key_add(name="Basis",from_mix=False))
        for bank,_,_ in LID_BANKS:
            for control,(_,label,hint) in zip(banks[bank],LID_CONTROLS):
                prop="face_"+control
                rig[prop]=0.
                added.append(prop)
                rig.id_properties_ui(prop).update(min=-1.,max=1.,default=0.,description=hint)
                config["sliders"].append([control,"eyes",label,hint])
        for name,(side,key,direction,data) in zip(key_names,offsets):
            shape=body.shape_key_add(name=name,from_mix=False)
            made.append(shape)
            shape.data.foreach_set("co",data.ravel())
            driver=shape.driver_add("value").driver
            for alias,bank in (("both","both"),("local",side)):
                var=driver.variables.new()
                var.name=alias
                var.targets[0].id=rig
                var.targets[0].data_path=f'["face_lid_{bank}_{key}"]'
            driver.expression=f"min(1.,max(0.,{direction}*(both+local)))"
    except Exception:
        for shape in reversed(made):
            body.shape_key_remove(shape)
        for prop in added:
            del rig[prop]
        raise
    previous=config["id"]
    config.setdefault("preset_migrations",{})[previous]={"id":previous,"keys":list(old)}
    config["id"]+="-lid-detail-v1"
    config["lid_detail"]=banks
    rig[LAYOUT]=json.dumps(config,ensure_ascii=False)
    rig.update_tag()
    context.view_layer.update()
    return True


class FACE_STUDIO_OT_eye_detail(bpy.types.Operator):
    bl_idname="face_studio.eye_detail"
    bl_label="添加通用眼形细调"
    bl_options={"REGISTER","UNDO"}

    @classmethod
    def poll(cls, context):
        rig=editable_rig(context)
        return rig is not None and context.mode=="OBJECT" and not layout(rig).get("lid_detail")

    def execute(self,context):
        try:
            add_eye_detail(context,editable_rig(context))
        except (RuntimeError,ValueError) as error:
            self.report({"ERROR"},str(error))
            return {"CANCELLED"}
        return {"FINISHED"}


class FACE_STUDIO_OT_reset(bpy.types.Operator):
    bl_idname="face_studio.reset"
    bl_label="复位"
    bl_options={"REGISTER","UNDO"}
    section: StringProperty(default="")
    stage: StringProperty(default="")
    lid_scope: EnumProperty(
        items=(("none", "常规", ""), ("bank", "当前眼形", ""), ("all", "全部眼形", "")),
        default="none",
    )

    def execute(self,context):
        rig=editable_rig(context)
        if rig is None:
            return {"CANCELLED"}
        config = layout(rig)
        if self.lid_scope == "none":
            keys = [row[0] for row in stage_rows(config, self.stage, self.section)]
        else:
            banks = config.get("lid_detail")
            if not banks:
                return {"CANCELLED"}
            if self.lid_scope == "bank":
                keys = banks[context.scene.face_studio_lid_bank]
            else:
                keys = [key for group in banks.values() for key in group]
        set_values(rig,dict.fromkeys(keys,0.),context)
        return {"FINISHED"}


class FACE_STUDIO_OT_export(bpy.types.Operator,ExportHelper):
    bl_idname="face_studio.export_preset"
    bl_label="保存捏脸预设"
    filename_ext=".json"
    filter_glob: StringProperty(default="*.json",options={"HIDDEN"})

    def execute(self,context):
        rig=editable_rig(context)
        if rig is None:
            return {"CANCELLED"}
        payload={"schema_version":1,"layout":layout(rig)["id"],"values":current_values(rig)}
        try:
            Path(self.filepath).write_text(json.dumps(payload,indent=2)+"\n",encoding="utf-8")
        except OSError as e:
            self.report({"ERROR"},str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


class FACE_STUDIO_OT_import(bpy.types.Operator,ImportHelper):
    bl_idname="face_studio.import_preset"
    bl_label="加载捏脸预设"
    bl_options={"REGISTER","UNDO"}
    filename_ext=".json"
    filter_glob: StringProperty(default="*.json",options={"HIDDEN"})

    def execute(self,context):
        rig=editable_rig(context)
        if rig is None:
            return {"CANCELLED"}
        try:
            values=validated_values(rig,json.loads(Path(self.filepath).read_text(encoding="utf-8")))
        except (ValueError,OSError) as e:
            self.report({"ERROR"},str(e))
            return {"CANCELLED"}
        set_values(rig,values,context)
        return {"FINISHED"}


class FACE_STUDIO_PT_panel(bpy.types.Panel):
    bl_label="捏脸"
    bl_idname="FACE_STUDIO_PT_panel"
    bl_space_type="VIEW_3D"
    bl_region_type="UI"
    bl_category="脸部"

    def draw(self,context):
        ui=self.layout
        rig=editable_rig(context)
        if rig is None:
            ui.label(text="请打开带 Face Studio 的角色文件")
            return
        config=layout(rig)
        stages=bool(config.get("placement_controls"))
        stage=context.scene.face_studio_stage if stages else ""
        if stages:
            ui.prop(context.scene,"face_studio_stage",expand=True)
        if stage=="placement":
            ui.prop(context.scene,"face_studio_part")
            group=context.scene.face_studio_part
        else:
            ui.prop(context.scene,"face_studio_section",expand=True)
            group=context.scene.face_studio_section
        controls=stage_rows(config,stage,group)
        lid_detail=config.get("lid_detail")
        if group=="eyes" and stage!="placement":
            if lid_detail:
                by_key={row[0]:row for row in controls}
                detailed={key for keys in lid_detail.values() for key in keys}
                controls=[row for row in controls if row[0] not in detailed]
                sub=ui.box()
                sub.prop(context.scene,"face_studio_lid_bank",expand=True)
                for key in lid_detail[context.scene.face_studio_lid_bank]:
                    sub.prop(rig,f'["face_{key}"]',text=by_key[key][2],slider=True)
                buttons = sub.row(align=True)
                label = {"both": "双眼联动", "l": "左眼偏移", "r": "右眼偏移"}
                bank = context.scene.face_studio_lid_bank
                buttons.operator("face_studio.reset", text="复位" + label[bank]).lid_scope = "bank"
                buttons.operator("face_studio.reset", text="复位全部眼形").lid_scope = "all"
            else:
                ui.operator("face_studio.eye_detail")
        if group=="shape" and config.get("shape_groups"):
            by_key={entry[0]:entry for entry in controls}
            for title,keys in config["shape_groups"]:
                form=ui.box().column(align=True)
                form.label(text=title)
                for key in keys:
                    form.prop(rig,f'["face_{key}"]',text=by_key[key][2],slider=True)
        else:
            form=ui.column(align=True)
            for key,_,label,_ in controls:
                form.prop(rig,f'["face_{key}"]',text=label,slider=True)
        row=ui.row(align=True)
        local=row.operator("face_studio.reset",text="复位整个眼眉组" if group=="eyes" else "复位本组")
        local.section=group
        local.stage=stage
        reset=row.operator("face_studio.reset",text="全部复位")
        reset.section=""
        reset.stage=""
        if stages:
            step=ui.operator("face_studio.reset",text="复位当前步骤")
            step.section=""
            step.stage=stage
        row=ui.row(align=True)
        row.operator("face_studio.export_preset",text="保存预设")
        row.operator("face_studio.import_preset",text="加载预设")


CLASSES=(FACE_STUDIO_OT_eye_detail,FACE_STUDIO_OT_reset,FACE_STUDIO_OT_export,FACE_STUDIO_OT_import,FACE_STUDIO_PT_panel)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.face_studio_lid_bank=EnumProperty(name="眼形细调",items=LID_BANKS,default="both")
    bpy.types.Scene.face_studio_section=EnumProperty(name="部位",items=SECTIONS,default="shape")
    bpy.types.Scene.face_studio_stage=EnumProperty(
        name="步骤",items=(("placement","整体定位","移动五官位置"),
                          ("detail","局部修形","调整五官形状和大小")),default="placement")
    bpy.types.Scene.face_studio_part=EnumProperty(name="部位",items=PARTS,default="eye_l")


def unregister():
    del bpy.types.Scene.face_studio_lid_bank
    del bpy.types.Scene.face_studio_part
    del bpy.types.Scene.face_studio_stage
    del bpy.types.Scene.face_studio_section
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__=="__main__":
    register()
