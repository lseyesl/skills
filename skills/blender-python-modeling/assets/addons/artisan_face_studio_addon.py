"""Blender sidebar for face-shape sliders carried by a Face Studio rig."""

bl_info = {
    "name": "Face Studio",
    "author": "归灯镇",
    "version": (1, 3, 0),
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


class FACE_STUDIO_OT_reset(bpy.types.Operator):
    bl_idname="face_studio.reset"
    bl_label="复位"
    bl_options={"REGISTER","UNDO"}
    section: StringProperty(default="")
    stage: StringProperty(default="")

    def execute(self,context):
        rig=editable_rig(context)
        if rig is None:
            return {"CANCELLED"}
        keys=[row[0] for row in stage_rows(layout(rig),self.stage,self.section)]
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
        local=row.operator("face_studio.reset",text="复位本组")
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


CLASSES=(FACE_STUDIO_OT_reset,FACE_STUDIO_OT_export,FACE_STUDIO_OT_import,FACE_STUDIO_PT_panel)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.face_studio_section=EnumProperty(name="部位",items=SECTIONS,default="shape")
    bpy.types.Scene.face_studio_stage=EnumProperty(
        name="步骤",items=(("placement","整体定位","移动五官位置"),
                          ("detail","局部修形","调整五官形状和大小")),default="placement")
    bpy.types.Scene.face_studio_part=EnumProperty(name="部位",items=PARTS,default="eye_l")


def unregister():
    del bpy.types.Scene.face_studio_part
    del bpy.types.Scene.face_studio_stage
    del bpy.types.Scene.face_studio_section
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__=="__main__":
    register()
