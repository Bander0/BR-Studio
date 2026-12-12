"""Repair Unity TMP via its existing dynamic global fallback and verified font data."""
from pathlib import Path

import display_font

MAX_RESOURCES=96*1024*1024
SETTINGS='TMP_Settings'
FONT_ASSET='TMP_FontAsset'


def script_for(obj):
    from UnityPy.helpers.Tpk import get_typetree_node
    head=obj.parse_as_object(get_typetree_node(obj.class_id,obj.version),check_read=False)
    return head.m_Script.deref_parse_as_object()


def install_schema(environment,root,reference,settings):
    """Read stripped IL2CPP metadata when the assets omit their schemas."""
    if getattr(settings.serialized_type,'node',None):
        return
    try:
        from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator
        dll=root/'GameAssembly.dll'
        metadata=reference.parent/'il2cpp_data'/'Metadata'/'global-metadata.dat'
        if not dll.is_file() or not metadata.is_file():
            raise ValueError('Unity metadata files are unavailable')
        if dll.stat().st_size>384*1024*1024 or metadata.stat().st_size>64*1024*1024:
            raise ValueError('Unity metadata exceeds the repair size limit')
        g=TypeTreeGenerator(settings.assets_file.unity_version,'AssetsTools')
        g.load_il2cpp(dll.read_bytes(),metadata.read_bytes())
        underlying=g.get_nodes
        g.get_nodes=lambda assembly,fullname:underlying(assembly.removesuffix('.dll'),fullname)
        environment.typetree_generator=g
    except (ImportError,OSError,RuntimeError,AssertionError) as exc:
        raise ValueError('Unable to read Unity TMP type schemas') from exc


def single_local(file,ref,kind):
    if not isinstance(ref,dict) or ref.get('m_FileID')!=0 or not ref.get('m_PathID'):
        return None
    result=file.objects.get(ref['m_PathID'])
    return result if result and result.type.name==kind else None


def unchanged_schema(obj,tree):
    old=obj.get_raw_data()
    if obj.save_typetree(tree)!=old:
        raise ValueError('Unity TMP schema did not reproduce the original asset')


def repair(runtime,source,raw,required):
    import UnityPy
    environment=UnityPy.Environment()
    # External MonoScript metadata may be in the neighboring build assets.
    dependencies=[source.parent/'globalgamemanagers.assets']
    if source.suffix.casefold()=='.bundle':
        dependencies.extend(sorted(runtime.glob('*_Data/globalgamemanagers.assets')))
    for path in dict.fromkeys(dependencies):
        if path!=source and path.is_file() and path.stat().st_size<MAX_RESOURCES:
            environment.load_file(path.read_bytes(),name=str(path))
    container=environment.load_file(raw,name=str(source))
    if container is None: return None
    data_files=(container,) if hasattr(container,'objects') else tuple(
        item for item in container.files.values() if hasattr(item,'objects'))
    if not data_files: return None
    settings=[]
    for file in data_files:
        for obj in file.objects.values():
            if obj.type.name!='MonoBehaviour': continue
            try:
                script=script_for(obj)
            except (ValueError,OSError,AttributeError,KeyError,IndexError):
                continue
            if script.m_ClassName==SETTINGS and script.m_Namespace=='TMPro':
                settings.append((file,obj))
    if len(settings)!=1: return None
    file,settings_obj=settings[0]
    install_schema(environment,runtime,source,settings_obj)
    state=settings_obj.read_typetree()
    default=single_local(file,state.get('m_defaultFontAsset'),'MonoBehaviour')
    global_fallback=state.get('m_fallbackFontAssets')
    if default is None or not isinstance(global_fallback,list):
        raise ValueError('Unity TMP settings have no readable local default font')
    initial=default.read_typetree()
    refs=[*global_fallback,*initial.get('m_FallbackFontAssetTable',[])]
    if initial.get('m_AtlasPopulationMode')==1:
        refs.append({'m_FileID':0,'m_PathID':default.path_id})
    candidates=[]
    for ref in refs:
        obj=single_local(file,ref,'MonoBehaviour')
        if obj is None: continue
        tree=obj.read_typetree()
        if tree.get('m_AtlasPopulationMode')!=1: continue
        existing=single_local(file,tree.get('m_SourceFontFile'),'Font')
        if existing and (ref,existing) not in candidates:
            candidates.append((ref,existing))
    if len(candidates)!=1:
        raise ValueError('Unity TMP repair needs one unambiguous local dynamic fallback font')
    ref,font_obj=candidates[0]
    font=font_obj.read()
    font_bytes=bytes(font.m_FontData or [])
    updated=display_font.augment(font_bytes,required)
    if updated==font_bytes and ref in global_fallback:
        return raw,0
    unchanged_schema(settings_obj,state)
    if ref not in global_fallback:
        global_fallback.append(dict(ref))
        expected_settings=settings_obj.save_typetree(state)
    else:
        expected_settings=settings_obj.get_raw_data()
    font.m_FontData=list(updated)
    font.save()
    new=container.save()
    verified=UnityPy.Environment().load_file(new,name=str(source))
    verified_files=(verified,) if hasattr(verified,'objects') else tuple(
        item for item in verified.files.values() if hasattr(item,'objects'))
    matches=[f for f in verified_files if f.name==file.name]
    if len(matches)!=1 or set(matches[0].objects)!=set(file.objects):
        raise ValueError('Unity font repair changed the object inventory')
    check=matches[0].objects
    if (bytes(check[font_obj.path_id].read().m_FontData)!=updated
            or check[settings_obj.path_id].get_raw_data()!=expected_settings):
        raise ValueError('Unity font repair did not survive serialization')
    return new,1


def discover(root,text_output,required,backups):
    import core
    if not required:
        raise ValueError('Approve Arabic translations before repairing the game font.')
    # Prefer the global Unity resource. Search translated bundles only when
    # there is no eligible global resource to avoid guessing between fonts.
    stages=[
        sorted(root.glob('*_Data/resources.assets')),
        sorted(core.safe_path(root,relative) for relative in text_output
               if Path(relative).suffix.casefold() in {'.bundle','.unity3d','.asset'}),
    ]
    reasons=[]
    for paths in stages:
        matches=[]
        for path in paths:
            relative=path.relative_to(root).as_posix()
            path=core.safe_path(root,relative)
            try:
                if path.stat().st_size>MAX_RESOURCES:
                    continue
                original=core.original_asset(root,relative,backups)
                raw=text_output.get(relative,original)
                result=repair(root,path,raw,required)
                if result is not None:
                    matches.append((relative,original,result[0]))
            except (OSError,ValueError,RuntimeError,AttributeError,IndexError,KeyError) as exc:
                reasons.append(f'{relative}: {exc}')
        if len(matches)>1:
            raise ValueError('Several Unity TMP settings matched. The game font is ambiguous.')
        if matches:
            relative,original,result=matches[0]
            return matches[0] if result!=original else None
    message='No supported embedded Unity TMP font was found.'
    raise ValueError(message+(' '+reasons[0] if reasons else ''))
