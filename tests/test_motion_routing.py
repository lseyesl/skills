"""Catalog retrieval regressions, independent of live model selection."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'skills/blender-python-modeling/scripts'))
from knowledge_catalog import load_catalog, search


class MotionRouting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = load_catalog(ROOT/'skills')

    def test_primary_result(self):
        cases = {
            'continuous-action.screen-motion': ['只测无骨架道具的画面横向位移和相机出框'],
            'continuous-action.wave-fit': ['修正短臂角色站定挥手遮脸和脚滑'],
            'continuous-action.performance-layers': ['给已有角色加眨眼和衣摆跟随'],
            'film-directing.production': ['做一个黏土小女孩追蝴蝶的视频', '从分镜开始制作三维动画短片，人物建模到动作生成并渲染 MP4，检查成片'],
            'shadow-puppet-animation.quality-review': ['皮影动画审查，检查幕面效果'],
            'continuous-action.ajian-motion': [
                '让已有 GNM 小女孩原地向右看并挥手两次，双脚固定',
                '让小女孩先看蝴蝶，再抬起右手挥两下', '生成一段4秒的跑步动画，保存为JSON',
                '双脚固定，先移重心再点头挥手', 'Ajian Motion', '阿笺动作',
                '只生成走路动作JSON，不做成片', '用现有角色做一段走路动画',
                '让 NPC 挥手打招呼', '用7个关键姿势重建站定动作', '角色眼球盯着蝴蝶，手抓杯柄',
                '动作事件时间轴', '已有动作 JSON 转 BVH', '只检查 Ajian Motion 动作诊断',
                '拿起杯子再放回桌上', 'NPC挥手'],
            'continuous-action.retargeting': ['给短腿角色规划步态，解决脚滑','让角色跳跃'],
            'continuous-action.pose-references': ['从项目动作生成侧面行走精灵图'],
            'blender.dollkit': ['根据正侧背三视图用 DollKit 做一个可换装角色'],
            'blender.character-references': ['用 GNM 创建人体基础模型，不做动画'],
            'blender.gnm-triposg': ['TripoSG 生成的外套绑定到已有 GNM 身体'],
            'blender.character-delivery': ['角色眨眼，缺少表情节点', 'Godot NPC 缺少表情节点，检查眼球和口型'],
            'animation-principles.motion-review': ['检查已有的视频', '只审动画短片，检查动作是否连贯', '原速审查挥手的预备、节奏和收势','只检查这段挥手动作的节奏和收势，不生成动画'],
            'film-directing.script-to-shot': ['只写小女孩追蝴蝶的分镜，不做动画'],
            'shadow-puppet-animation.motion-direction': ['皮影人物侧身行走，修正袖口遮挡'],
        }
        for expected, prompts in cases.items():
            for prompt in prompts:
                with self.subTest(prompt=prompt):
                    self.assertEqual(search(self.entries, prompt)[0]['id'], expected)

    def test_source_exclusion(self):
        for prompt in ['用现有 Mixamo FBX 给短腿角色重定向，不要用 Ajian Motion',
                       '不用 Ajian Motion，只使用 Mixamo']:
            ids = [x['id'] for x in search(self.entries, prompt, limit=100)]
            self.assertNotIn('continuous-action.ajian-motion', ids)
            self.assertEqual(ids[0], 'continuous-action.retargeting')

    def test_explicit_tasks(self):
        for task in ['query','inspect','animate','repair','export','convert']:
            self.assertEqual(search(self.entries, 'Ajian Motion', task)[0]['id'],
                             'continuous-action.ajian-motion')


if __name__ == '__main__':
    unittest.main()
