import hou
import os
import re
import json

try:
    import octane_material_builder
except ImportError:
    pass

class UnifiedMaterialBuilder:
    def __init__(self, engine='octane'):
        """
        Initializes the unified builder. 
        :param engine: 'octane' or 'redshift'. Can be driven dynamically via HDA parameter.
        """
        # 1. Global / State Variables
        self.engine = engine.lower()
        self.node = hou.pwd()
        self.mat_node = hou.node(f"{self.node.path()}/material1")
        
        try:
            self.directory = self.node.parm('directory').unexpandedString()
        except hou.OperationFailed:
            self.directory = self.node.parm('directory').evalAsString()
            
        self.directory_path = self.node.parm('directory').eval()
        self.iteration = 0
        
        # Pre-compile regex for performance
        self.clean_name_re = re.compile(r'[^a-zA-Z0-9]+$')
        self.json_height_re = re.compile(r"([0-9]*\.?[0-9]+)")
        
        # 2. Setup the Material Network subnet
        self.matnet = self._get_or_create_matnet()
        self.preview_keywords = {"Preview", "preview"} 

        # 3. Setup Config and Map Files
        self.channel_configs = self._setup_config()
        self.cached_files = self._cache_directory_files()
        self.material_inventory = self._scan_and_map_textures()

    def _setup_config(self):
        """Centralizes channel configurations and maps parameters dynamically based on the target renderer."""
        configs = {
            'basecolor': {'suffixes': self.node.parm('basecolor_suffix').eval().split(), 'dir_parm': 'basecolordir'},
            'ao': {'suffixes': self.node.parm('ambientocclusion_suffix').eval().split(), 'dir_parm': 'aodir'},
            'specular': {'suffixes': self.node.parm('specular_suffix').eval().split(), 'dir_parm': 'speculardir'},
            'roughness': {'suffixes': self.node.parm('roughness_suffix').eval().split(), 'dir_parm': 'roughnessdir'},
            'metallic': {'suffixes': self.node.parm('metallic_suffix').eval().split(), 'dir_parm': 'metallicdir'},
            'opacity': {'suffixes': self.node.parm('opacity_suffix').eval().split(), 'dir_parm': 'opacitydir'},
            'normal': {'suffixes': self.node.parm('normal_suffix').eval().split(), 'dir_parm': 'normaldir'},
            'displacement': {'suffixes': self.node.parm('displacement_suffix').eval().split(), 'dir_parm': 'displacementdir'},
            'emission': {'suffixes': self.node.parm('emission_suffix').eval().split(), 'dir_parm': 'emissivedir'},
            # Older HDA instances have no translucency parms; fall back to the default suffix.
            'translucency': {'suffixes': self._suffixes('translucency_suffix', 'translucency'), 'dir_parm': 'translucencydir'}
        }

        if self.engine == 'octane':
            configs['basecolor'].update({'type': 'NT_TEX_IMAGE', 'color_space': 'NAMED_COLOR_SPACE_SRGB', 'input': 'baseColor'})
            configs['ao'].update({'type': 'NT_TEX_IMAGE', 'color_space': 'NAMED_COLOR_SPACE_OTHER'})
            configs['specular'].update({'type': 'NT_TEX_FLOATIMAGE', 'color_space': 'NAMED_COLOR_SPACE_OTHER', 'input': 'specular'})
            configs['roughness'].update({'type': 'NT_TEX_FLOATIMAGE', 'color_space': 'NAMED_COLOR_SPACE_OTHER', 'input': 'roughness'})
            configs['metallic'].update({'type': 'NT_TEX_FLOATIMAGE', 'color_space': 'NAMED_COLOR_SPACE_OTHER', 'input': 'metallic'})
            configs['opacity'].update({'type': 'NT_TEX_FLOATIMAGE', 'color_space': 'NAMED_COLOR_SPACE_OTHER', 'input': 'opacity'})
            configs['normal'].update({'type': 'NT_TEX_IMAGE', 'color_space': 'NAMED_COLOR_SPACE_OTHER', 'input': 'normal'})
            configs['displacement'].update({'type': 'NT_TEX_FLOATIMAGE', 'color_space': 'NAMED_COLOR_SPACE_OTHER', 'input': 'displacement'})
            configs['emission'].update({'type': 'NT_TEX_IMAGE', 'color_space': 'NAMED_COLOR_SPACE_SRGB', 'input': 'emission'})
            configs['translucency'].update({'type': 'NT_TEX_IMAGE', 'color_space': 'NAMED_COLOR_SPACE_SRGB', 'input': 'transmissionColor'})
            self.file_parm = 'A_FILENAME'
            self.cs_parm = 'colorSpace'

        elif self.engine == 'redshift':
            for k in configs: configs[k]['type'] = 'redshift::TextureSampler'
            configs['basecolor'].update({'color_space': 'Auto', 'input': 'base_color'})
            configs['ao'].update({'color_space': 'Auto'})
            configs['specular'].update({'color_space': 'Raw', 'input': 'refl_weight'})
            configs['roughness'].update({'color_space': 'Raw', 'input': 'refl_roughness'})
            configs['metallic'].update({'color_space': 'Raw', 'input': 'metalness'})
            configs['opacity'].update({'color_space': 'Auto', 'input': 'opacity_color'})
            configs['normal'].update({'color_space': 'Raw', 'input': 'bump_input'})
            configs['displacement'].update({'color_space': 'Raw', 'input': 'Displacement'})
            configs['emission'].update({'color_space': 'auto', 'input': 'emission_color'})
            configs['translucency'].update({'color_space': 'sRGB', 'input': 'refr_color'})
            self.file_parm = 'tex0'
            self.cs_parm = 'tex0_colorSpace'

        return configs

    def _suffixes(self, parm_name, default):
        """Suffix list from a string parm, or [default] when the parm doesn't exist."""
        parm = self.node.parm(parm_name)
        return parm.eval().split() if parm else [default]

    def _cache_directory_files(self):
        """Pre-scans the directory to avoid repeated OS calls."""
        files = []
        if os.path.exists(self.directory_path):
            valid_exts = ('.png', '.jpg', '.tga', '.tif', '.exr')
            for filename in os.listdir(self.directory_path):
                if not any(p in filename for p in self.preview_keywords):
                    if filename.lower().endswith(valid_exts):
                        files.append(filename)
        return files

    def _scan_and_map_textures(self):
        """Builds a master dictionary mapping base names to their respective texture files in O(N) complexity."""
        inventory = {}
        suffix_to_channel = {}
        
        for chan_name, config in self.channel_configs.items():
            for suffix in config['suffixes']:
                suffix_to_channel[suffix.lower()] = chan_name
                
        sorted_suffixes = sorted(suffix_to_channel.keys(), key=len, reverse=True)

        for filename in self.cached_files:
            name_part = os.path.splitext(filename)[0]
            name_lower = name_part.lower()
            
            for suffix in sorted_suffixes:
                idx = name_lower.rfind(suffix)
                if idx != -1:
                    base_name = name_part[:idx]
                    base_name = self.clean_name_re.sub('', base_name)
                    
                    if base_name:
                        if base_name not in inventory:
                            inventory[base_name] = {}
                        channel_type = suffix_to_channel[suffix]
                        inventory[base_name][channel_type] = filename
                    break 
                        
        return inventory

    def _get_megascans_displacement_scale(self):
        """Scans for a JSON file and attempts to extract Megascans height scale."""
        if not os.path.exists(self.directory_path):
            return None
            
        for filename in os.listdir(self.directory_path):
            if filename.lower().endswith('.json'):
                filepath = os.path.join(self.directory_path, filename)
                try:
                    with open(filepath, 'r') as f:
                        data = json.load(f)
                        
                        def find_height(obj):
                            if isinstance(obj, dict):
                                if obj.get("key") == "height" and "value" in obj:
                                    return obj.get("value")
                                for k, v in obj.items():
                                    result = find_height(v)
                                    if result is not None: return result
                            elif isinstance(obj, list):
                                for item in obj:
                                    result = find_height(item)
                                    if result is not None: return result
                            return None
                            
                        val_str = find_height(data)
                        if val_str:
                            match = self.json_height_re.search(str(val_str))
                            if match: return float(match.group(1))
                except Exception:
                    continue 
        return None

    def _get_or_create_matnet(self):
        """Creates or retrieves the AX_MATNET subnet."""
        matnet = hou.node(f"{self.node.path()}/AX_MATNET")
        if matnet is None:
            matnet = self.node.createNode('matnet', 'AX_MATNET')
        return matnet

    def set_groups(self, total_materials, name):
        """Sets the group and material path parameters on the HDA and internal nodes."""
        if not self.mat_node:
            return

        self.mat_node.parm('num_materials').set(total_materials)
        self.mat_node.parm(f'shop_materialpath{self.iteration}').set(f'../AX_MATNET/{name}')
        self.node.parm('groupnum').set(total_materials)
        
        groupnum_parm = self.node.parm(f'groupnum{self.iteration}')
        if groupnum_parm:
            self.mat_node.parm(f'group{self.iteration}').set(groupnum_parm)
            
        self.mat_node.parm(f'group{self.iteration}').set(f'@shop_materialpath={name}')
        
        texsets_parm = self.node.parm('texSets')
        if texsets_parm:
            texsets_parm.set(total_materials)

    def get_or_create_material(self, name):
        """Retrieves existing material networks or creates them natively based on the active engine."""
        is_new = False
        material = self.matnet.node(name)
        
        if self.engine == 'octane':
            if not material:
                is_new = True
                material = octane_material_builder.createMaskedOctaneSubnet(target_node=self.matnet, name=name)
                
            material_node, output_node = None, material.node('surface_output')
            
            if output_node and len(output_node.inputs()) > 0:
                material_node = output_node.inputs()[0]
                
            if not material_node:
                for child in material.children():
                    if 'STANDARD_SURFACE' in child.type().name().upper():
                        material_node = child
                        if output_node: output_node.setInput(0, material_node)
                        break
                        
            if not material_node:
                material_node = material.createNode('NT_MAT_STANDARD_SURFACE')
                if output_node: output_node.setInput(0, material_node)
            return material, material_node, output_node, is_new
            
        elif self.engine == 'redshift':
            if not material:
                is_new = True
                material = self.matnet.createNode('redshift_vopnet', name)
                material.deleteItems(material.children())
                
            material_node, output_node = None, None
            
            for child in material.children():
                if child.type().name() == 'redshift::StandardMaterial':
                    material_node = child
                elif child.type().name() == 'redshift_material':
                    output_node = child
                    
            if not material_node: material_node = material.createNode('redshift::StandardMaterial')
            if not output_node: output_node = material.createNode('redshift_material')
                
            output_node.setNamedInput('Surface', material_node, 0)
            return material, material_node, output_node, is_new

    def _get_or_update_image_node(self, channel_key, material, name):
        """Internal helper utilizing engine-agnostic configuration parameters to update/create textures."""
        target_file = self.material_inventory.get(name, {}).get(channel_key)
        if not target_file: return None, None, False

        properties = self.channel_configs[channel_key]
        node_name = f"{name}_{channel_key}"
        
        file_path = os.path.join(self.directory, target_file)
        eval_file_path = os.path.join(self.directory_path, target_file)
        
        existing_image = material.node(node_name)
        texdir_parm = self.node.parm(f"{properties['dir_parm']}{self.iteration}")
        made_change = False

        if existing_image:
            image = existing_image
            current_eval_path = existing_image.parm(self.file_parm).evalAsString()
            ui_eval_path = texdir_parm.evalAsString() if texdir_parm else eval_file_path
            
            if current_eval_path != eval_file_path or ui_eval_path != eval_file_path:
                existing_image.parm(self.file_parm).set(file_path)
                if texdir_parm: texdir_parm.set(existing_image.parm(self.file_parm))
                made_change = True
        else:
            image = material.createNode(properties["type"])
            image.setName(node_name, unique_name=True)
            image.parm(self.file_parm).set(file_path)
            
            if "color_space" in properties:
                image.parm(self.cs_parm).set(properties["color_space"])
                
            if texdir_parm: texdir_parm.set(image.parm(self.file_parm))
            made_change = True

        return image, properties, made_change

    def setup_albedo_ao(self, material, material_node, name):
        """Handles combining Base Color and AO maps dynamically per engine."""
        albedo_img, _, albedo_changed = self._get_or_update_image_node('basecolor', material, name)
        ao_img, _, ao_changed = self._get_or_update_image_node('ao', material, name)
        
        made_change = albedo_changed or ao_changed
        if not albedo_img: return made_change
        
        base_color_input = self.channel_configs['basecolor']['input']
            
        if ao_img:
            mult_node_name = f"{name}_albedo_ao_mult"
            mult_node = material.node(mult_node_name)
            
            if not mult_node:
                mult_node_type = 'NT_TEX_MULTIPLY' if self.engine == 'octane' else 'redshift::RSMathMulVector'
                mult_node = material.createNode(mult_node_type)
                mult_node.setName(mult_node_name, unique_name=True)
                
                if self.engine == 'octane':
                    mult_node.setNamedInput('texture1', albedo_img, 0)
                    mult_node.setNamedInput('texture2', ao_img, 0)
                else:
                    mult_node.setNamedInput('input1', albedo_img, 0)
                    mult_node.setNamedInput('input2', ao_img, 0)
                made_change = True
                
            material_node.setNamedInput(base_color_input, mult_node, 0)
        else:
            material_node.setNamedInput(base_color_input, albedo_img, 0)
            
        return made_change

    def create_texture_node(self, channel_key, material, target_node, name, secondary_node_type=None, secondary_input='texture', defaults=None):
        """Wires standard nodes and optional secondary utilities using pre-mapped data."""
        image, _, made_change = self._get_or_update_image_node(channel_key, material, name)
        if not image: return False

        ch_input = self.channel_configs[channel_key]['input']

        if secondary_node_type:
            sec_node_name = f"{image.name()}_sec"
            secondary_node = material.node(sec_node_name)
            
            if not secondary_node:
                secondary_node = material.createNode(secondary_node_type)
                secondary_node.setName(sec_node_name, unique_name=True)
                secondary_node.setNamedInput(secondary_input, image, 0)
                target_node.setNamedInput(ch_input, secondary_node, 0)
                made_change = True
                
            if defaults:
                for param, value in defaults.items():
                    parm_obj = secondary_node.parm(param)
                    if parm_obj:
                        current_val = parm_obj.eval()
                        if isinstance(current_val, float) and isinstance(value, (int, float)):
                            if abs(current_val - value) > 0.00001:
                                parm_obj.set(value)
                                made_change = True
                        elif current_val != value:
                            parm_obj.set(value)
                            made_change = True
        else:
            target_node.setNamedInput(ch_input, image, 0)
            
        return made_change

    def setup_translucency(self, material, material_node, name):
        """Wires the translucency map into transmission colour, then sets transmission weight
        to 0.5 and thin walled on when the map is new or changed (so later edits survive)."""
        changed = self.create_texture_node('translucency', material, material_node, name)
        if changed:
            if self.engine == 'octane':
                weight, thin = 'transmission', 'thinWall'
            else:  # Redshift Standard Material
                weight, thin = 'refr_weight', 'refr_thin_walled'
            for parm_name, value in ((weight, 0.5), (thin, 1)):
                parm = material_node.parm(parm_name)
                if parm:
                    parm.set(value)
        return changed

    def build(self):
        """The main execution method that orchestrates the material creation and updates."""
        material_names = sorted(self.material_inventory.keys())
        total_materials = len(material_names)

        if total_materials == 0:
            hou.ui.displayMessage("No valid textures found in the selected directory.", severity=hou.severityType.Warning, title="No Textures Found")
            return

        custom_disp_scale = self._get_megascans_displacement_scale()
        disp_amount = custom_disp_scale if custom_disp_scale is not None else 0.01

        created_count, updated_count, skipped_count = 0, 0, 0

        for name in material_names:
            self.iteration += 1
            material, material_node, output_node, is_new = self.get_or_create_material(name)
            self.set_groups(total_materials, name)

            changes = [self.setup_albedo_ao(material, material_node, name)]
            
            if self.engine == 'octane':
                changes.extend([
                    self.create_texture_node('roughness', material, material_node, name),
                    self.create_texture_node('specular', material, material_node, name),
                    self.create_texture_node('metallic', material, material_node, name),
                    self.create_texture_node('normal', material, material_node, name),
                    self.create_texture_node('opacity', material, material_node, name),
                    self.setup_translucency(material, material_node, name),
                    self.create_texture_node('displacement', material, material_node, name,
                                             secondary_node_type='NT_VERTEX_DISPLACEMENT', defaults={'black_level': 0.5, 'amount': disp_amount}),
                    self.create_texture_node('emission', material, material_node, name, 
                                             secondary_node_type='NT_EMIS_TEXTURE', secondary_input='efficiency_or_texture')
                ])
            elif self.engine == 'redshift':
                changes.extend([
                    self.create_texture_node('roughness', material, material_node, name),
                    self.create_texture_node('metallic', material, material_node, name),
                    self.create_texture_node('opacity', material, material_node, name),
                    self.setup_translucency(material, material_node, name),
                    self.create_texture_node('emission', material, material_node, name),
                    self.create_texture_node('normal', material, material_node, name, 
                                             secondary_node_type='redshift::BumpMap', secondary_input='input', defaults={'inputType': '1'}),
                    self.create_texture_node('displacement', material, output_node, name, 
                                             secondary_node_type='redshift::Displacement', secondary_input='texMap', defaults={'scale': disp_amount})
                ])

            if is_new:
                created_count += 1
                material.layoutChildren()
            elif any(changes):
                updated_count += 1
                material.layoutChildren()
            else:
                skipped_count += 1
            
        self.matnet.layoutChildren() 

        msg_lines = [f"Processed {total_materials} {self.engine.capitalize()} material(s)."]
        if custom_disp_scale is not None: msg_lines.append(f"- JSON Custom Scale Applied: {custom_disp_scale}")
        if created_count > 0: msg_lines.append(f"- Created: {created_count}")
        if updated_count > 0: msg_lines.append(f"- Updated: {updated_count}")
        if skipped_count > 0: msg_lines.append(f"- Skipped (unchanged): {skipped_count}")
            
        hou.ui.displayMessage("\n".join(msg_lines), title="Material Builder Completed")

def execute(engine=None):
    """
    Entry point. By default, checks for a 'renderer' parameter on the HDA, 
    otherwise falls back to an explicit argument or 'octane' default.
    """
    if not engine:
        try:
            renderer_parm = hou.pwd().parm('renderer')
            engine = renderer_parm.evalAsString().lower() if renderer_parm else 'octane'
        except Exception:
            engine = 'octane'
            
    builder = UnifiedMaterialBuilder(engine=engine)
    builder.build()