import bpy
import numpy as np

#シェーディングノードで作成したマテリアルのチャンネルパッキングを行うアドオン
#現在はMetalicとRoughhnessのみ対応(Unity想定なので1-Roughness)

bl_info = {
    "name" : "ChannelPacker",
    "blender" : (5,3,0),
    "category": "Object",
}

#ChannelPackerに受け渡すプロパティ
class ChannelPacker_Property(bpy.types.PropertyGroup):
    resolution:bpy.props.IntProperty(
        name = "解像度の幅",
        default = 1024
    )
    texture_name:bpy.props.StringProperty(
        name = "テクスチャ名",
        default = "baked_texture"
    )
    packing_channel_R:bpy.props.EnumProperty(
        name = "Channel_R",
        items = [
            ("Metallic","Metallic",""),
            ("Roughness","Roughness",""),
        ],
        default = "Metallic"
    )
    packing_channel_G:bpy.props.EnumProperty(
            name = "Channel_G",
            items = [
                ("Metallic","Metallic",""),
                ("Roughness","Roughness",""),
            ],
            default = "Metallic"
        )
    packing_channel_B:bpy.props.EnumProperty(
            name = "Channel_B",
            items = [
                ("Metallic","Metallic",""),
                ("Roughness","Roughness",""),
            ],
            default = "Metallic"
        )
    packing_channel_A:bpy.props.EnumProperty(
            name = "Channel_A",
            items = [
                ("Metallic","Metallic",""),
                ("Roughness","Roughness",""),
            ],
            default = "Metallic"
        )
    
#UI
class ChannelPacker_UI(bpy.types.Panel):
    bl_label = "UI"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "ChannelPacker"


    def draw(self,context):
        layout = self.layout
        active_object = bpy.context.active_object
        if active_object != None:
            layout.label(text = "対象オブジェクト" + active_object.name)
        
        pack_setting = context.scene.pack_setting
        layout.prop(pack_setting,"resolution")
        layout.prop(pack_setting,"texture_name")
        layout.prop(pack_setting,"packing_channel_R")
        layout.prop(pack_setting,"packing_channel_G")
        layout.prop(pack_setting,"packing_channel_B")
        layout.prop(pack_setting,"packing_channel_A")

        layout.operator("object.channelpacker")


#チャンネルパッキングの処理本体
#プロパティで設定した項目をEmitベイク、texture_nameで指定した名前の画像のRGBAにベイクした値を流し込む（今回は係数のみのベイクの為白黒なので、Rの値を流す
# ）
class ChannelPacker(bpy.types.Operator):
    bl_idname = "object.channelpacker"
    bl_label = "ChannelPacking"

    def execute(self, context):

        

        if bpy.context.active_object != None:
            active_object = bpy.context.active_object
        else:
            self.report({"WARNING"},"オブジェクトを選択してください")
            return {'CANCELLED'}
        
        original_material = active_object.active_material
        if original_material != None:
            copy_material = original_material.copy()
        else:
            self.report({"WARNING"},"マテリアルがありません")
            return {'CANCELLED'}
        active_object.active_material = copy_material

        node = copy_material.node_tree
        outputNode = node.get_output_node("CYCLES")
        linkedNode = outputNode.inputs["Surface"]

        if linkedNode.is_linked == False:
            self.report({"WARNING"},"アウトプットノードのサーフェスにノードをつないでください")
            return {'CANCELLED'}

        linkedShader = linkedNode.links[0].from_node
        #ここまででリンクされているShaderの取得
        #ここからプロパティで設定した値別にノードをつなぎなおしてベイク
        settings = context.scene.pack_setting

        resolution = settings.resolution
        packing_channels = [
            settings.packing_channel_R,
            settings.packing_channel_G,
            settings.packing_channel_B,
            settings.packing_channel_A,
        ]
        #最終出力画像を定義
        packed_texture = bpy.data.images.new(settings.texture_name,resolution,resolution,alpha=True,)
        packed_texture.colorspace_settings.name = "Non-Color"

        pack_data = np.zeros((resolution,resolution,4),dtype = np.float32)
        

        #baked_textures = []

        for i,current_channel in enumerate(packing_channels):
            #ノードのつなげなおし
            if linkedShader.inputs[current_channel].is_linked:
                linked_socket = linkedShader.inputs[current_channel].links[0].from_socket
                node.links.remove(linkedShader.inputs[current_channel].links[0])
                emssion_link = node.links.new(linked_socket,linkedShader.inputs["Emission Color"])

                linkedShader.inputs["Emission Strength"].default_value = 1
                            
                
                #ベイク作業
                texnode = node.nodes.new(type = "ShaderNodeTexImage")
                baked_texture = bpy.data.images.new("bakedtexture",resolution,resolution,alpha=True,float_buffer=True,)
                texnode.image = baked_texture
                node.nodes.active = texnode
                bpy.context.scene.render.engine = "CYCLES"
                bpy.ops.object.bake(type = "EMIT")

                #書き込み
                baked_data = np.empty(resolution * resolution * 4, dtype=np.float32)
                baked_texture.pixels.foreach_get(baked_data)

                pack_value = baked_data.reshape(resolution,resolution,4)[:,:,0]

                #Unity向けにRoughhnessをSmoothnessに変換
                if current_channel == "Roughness":
                    pack_data[:,:,i] = 1-pack_value
                else:
                    pack_data[:,:,i] = pack_value
                
                #後始末(リンクを元に戻す)
                node.links.remove(emssion_link)
                node.links.new(linked_socket,linkedShader.inputs[current_channel])
                bpy.data.images.remove(baked_texture)
                node.nodes.remove(texnode)

            else:
                if current_channel == "Roughness":
                    pack_data[:,:,i] = 1-linkedShader.inputs[current_channel].default_value
                else:
                    pack_data[:,:,i] = linkedShader.inputs[current_channel].default_value
                
            
            
        packed_texture.pixels.foreach_set(pack_data.ravel())
        packed_texture.update()

        #作業用マテリアルの削除など    
        active_object.active_material = original_material
        bpy.data.materials.remove(copy_material)
        return{'FINISHED'}

#Blenderに機能を登録
classes = (ChannelPacker_Property, ChannelPacker_UI,ChannelPacker)




def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.pack_setting = bpy.props.PointerProperty(type=ChannelPacker_Property)

def unregister():
    del bpy.types.Scene.pack_setting
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

