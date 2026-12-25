"""Visible-region 2D evidence. No per-part registration, no 3D similarity claims."""
from pathlib import Path
import json, math, hashlib
import cv2
import numpy as np
from analyze_reference_images import foreground_mask, iou


def read(path):
    a=cv2.imread(str(path),cv2.IMREAD_UNCHANGED)
    if a is None: raise FileNotFoundError(path)
    return a


def annotations(path,image):
    a=json.loads(Path(path).read_text())
    if a.get('schema_version')!=1: raise ValueError('Unsupported annotation version')
    if a.get('image_size')!=[image.shape[1],image.shape[0]]: raise ValueError('Annotation/image dimensions differ')
    if not a.get('components'): raise ValueError('No trusted annotations; manual masks or polygons required')
    return a


def reference_masks(image,a,base):
    h,w=image.shape[:2]
    fg,_=foreground_mask(image[:,:,:3],image[:,:,3] if image.shape[2]==4 else None)
    if not .005<np.count_nonzero(fg)/fg.size<.95: raise ValueError('Unreliable foreground segmentation; supply alpha')
    masks={};evidence={}
    for name,item in a['components'].items():
        confidence=item.get('confidence',0)
        if not isinstance(confidence,(int,float)) or not 0<=confidence<=1: raise ValueError('Invalid annotation confidence')
        if confidence<.7 or item.get('status')=='not_evaluable':
            evidence[name]={'status':'not_evaluable','reason':item.get('reason','confidence below 0.7')};continue
        if 'mask' in item:
            m=read(Path(base)/item['mask'])
            if m.ndim==3:m=m[:,:,0]
            if m.shape!=(h,w): raise ValueError('Component mask size mismatch')
            m=(m>127).astype('uint8')*255
        elif 'polygon' in item:
            poly=np.asarray(item['polygon'])
            if poly.ndim!=2 or poly.shape[1]!=2 or len(poly)<3 or not np.isfinite(poly).all(): raise ValueError('Invalid annotation polygon')
            m=np.zeros((h,w),np.uint8);cv2.fillPoly(m,[poly.astype(np.int32)],255)
            m=cv2.bitwise_and(m,fg)
        else: raise ValueError('Trusted component needs explicit mask/polygon: '+name)
        if not np.any(m):raise ValueError('Empty trusted mask: '+name)
        masks[name]=m;evidence[name]={'status':'measured','confidence':confidence,'source':item.get('source','supplied annotation'),'scope':'visible pixels only'}
    return fg,masks,evidence


def boundary_distance(a,b,height):
    if not np.any(a) or not np.any(b):return None
    kernel=np.ones((3,3),np.uint8)
    aa=(a>0).astype(np.uint8);bb=(b>0).astype(np.uint8)
    ea=aa-cv2.erode(aa,kernel);eb=bb-cv2.erode(bb,kernel)
    da=cv2.distanceTransform(1-ea,cv2.DIST_L2,5);db=cv2.distanceTransform(1-eb,cv2.DIST_L2,5)
    return float((db[ea>0].mean()+da[eb>0].mean())/(2*height))


def align(reference,render,mode='none'):
    """One recorded global isotropic scale + translation; never deform parts."""
    if mode not in ['none','bbox_similarity']:raise ValueError('Only none/bbox_similarity alignment permitted')
    if reference.shape!=render.shape: raise ValueError('Alignment inputs must share canvas dimensions')
    if not np.any(reference) or not np.any(render):raise ValueError('Cannot align empty silhouettes')
    matrix=np.array([[1.,0.,0.],[0.,1.,0.]])
    before=iou(reference,render)
    if mode=='bbox_similarity':
        rx,ry,rw,rh=cv2.boundingRect(reference);x,y,w,h=cv2.boundingRect(render)
        scale=rh/h
        matrix=np.array([[scale,0,rx+(rw-1)/2-scale*(x+(w-1)/2)],[0,scale,ry-scale*y+(scale-1)/2]])
    transformed=cv2.warpAffine(render,matrix,(reference.shape[1],reference.shape[0]),flags=cv2.INTER_NEAREST)
    return matrix,{'mode':mode,'before':{'scale':1,'translation_px':[0,0]},'after':{'scale':float(matrix[0,0]),'translation_px':matrix[:,2].tolist()},'iou_before':before,'iou_after':iou(reference,transformed),'part_warps':False}


def color_delta(a,b,ma,mb):
    if not np.any(ma) or not np.any(mb):return None
    # Float OpenCV Lab yields CIE L*a*b* units; median is robust to small highlights.
    la=cv2.cvtColor(a[:,:,:3].astype(np.float32)/255,cv2.COLOR_BGR2LAB)
    lb=cv2.cvtColor(b[:,:,:3].astype(np.float32)/255,cv2.COLOR_BGR2LAB)
    ca=np.median(la[ma>0],axis=0);cb=np.median(lb[mb>0],axis=0)
    return {'delta_e76':float(np.linalg.norm(ca-cb)),'reference_lab':ca.tolist(),'render_lab':cb.tolist(),'status':'descriptive','reason':'Reference illumination is unknown; albedo comparison is not intrinsic reflectance recovery.'}


def sampled_colors(image,masks):
    """Robust observed sRGB, not intrinsic material/lighting decomposition."""
    out={}
    for name,mask in masks.items():
        pixels=image[:,:,:3][mask>0]
        if not len(pixels):continue
        bgr=np.median(pixels,axis=0).round().astype(int)
        out[name]={'hex':'#'+''.join(f'{v:02X}' for v in bgr[::-1]),'sample_count':len(pixels),'scope':'observed reference color; illumination unknown'}
    return out


def pixel_coordinates(value, description):
    """Validate the shape of a point before applying canvas bounds."""
    try:
        point = np.asarray(value, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{description}: expected two numeric pixel coordinates") from exc
    if point.shape != (2,) or not np.isfinite(point).all():
        raise ValueError(f"{description}: expected two finite pixel coordinates")
    return point


def inside_canvas(point, width, height):
    return 0 <= point[0] < width and 0 <= point[1] < height


def landmark_measurements(reference, projected, transform, width, height, normalization):
    items = []
    for number, (name, annotation) in enumerate(reference.items(), 1):
        confidence = annotation.get("confidence", 0)
        if type(confidence) not in (int, float) or not 0 <= confidence <= 1:
            raise ValueError(f"{name}: invalid landmark confidence")
        excluded = annotation.get("status") == "not_evaluable"
        item = {"number": number, "name": name, "status": "not_evaluable",
                "confidence": confidence, "expected_in_comparison": confidence >= .7 and not excluded}
        target = annotation.get("xy")
        if target is not None:
            target = pixel_coordinates(target, f"{name} reference")
            item["reference_px"] = target.tolist()
        model = projected.get(name)
        if model is not None:
            point = pixel_coordinates(model, f"{name} model projection")
            point = transform[:, :2] @ point + transform[:, 2]
            item["render_px"] = point.tolist()
        if excluded:
            item["reason"] = annotation.get("reason", "excluded_reference_landmark")
        elif confidence < .7:
            item["reason"] = "low_reference_confidence"
        elif target is None:
            item["reason"] = "missing_reference_pixel"
        elif not inside_canvas(target, width, height):
            item["reason"] = "reference_outside_canvas"
        elif model is None:
            item["reason"] = "missing_model_projection"
        elif not inside_canvas(point, width, height):
            item["reason"] = "projection_outside_canvas"
        else:
            item["status"] = "measured"
            item["error_normalized"] = float(np.linalg.norm(target - point) / normalization)
        items.append(item)
    return items


def landmark_review_image(reference, model, landmarks, model_title):
    """Draw matching IDs independently on each source to expose wrong correspondences."""
    height, width = reference.shape[:2]
    margin = 12
    header = 34
    panels = np.full((header + height + margin, 2 * width + 3 * margin, 3), 34, np.uint8)
    for index, (title, image, field) in enumerate((
        ("REFERENCE", reference, "reference_px"),
        (model_title, model, "render_px"),
    )):
        left = margin + index * (margin + width)
        panel = image.copy()
        for item in landmarks:
            if field not in item or not inside_canvas(item[field], width, height):
                continue
            x, y = np.clip(np.rint(item[field]).astype(int), (0, 0), (width - 1, height - 1))
            color = (70, 220, 120) if item["status"] == "measured" else (40, 195, 255)
            point = (int(x), int(y))
            cv2.circle(panel, point, 4, (16, 16, 16), 3, cv2.LINE_AA)
            cv2.circle(panel, point, 4, color, 1, cv2.LINE_AA)
            identifier = str(item["number"])
            text_width = cv2.getTextSize(identifier, cv2.FONT_HERSHEY_SIMPLEX, .45, 1)[0][0]
            origin = (max(0, min(x + 7, width - text_width - 1)), max(11, min(y - 6, height - 1)))
            cv2.putText(panel, identifier, origin, cv2.FONT_HERSHEY_SIMPLEX, .45, (16, 16, 16), 3, cv2.LINE_AA)
            cv2.putText(panel, identifier, origin, cv2.FONT_HERSHEY_SIMPLEX, .45, color, 1, cv2.LINE_AA)
        panels[header:header + height, left:left + width] = panel
        cv2.putText(panels, title, (left, 23), cv2.FONT_HERSHEY_SIMPLEX, .52, (240, 240, 240), 1, cv2.LINE_AA)
    return panels


def evaluate(reference,annotation,render_dir,output,alignment='none'):
    ref=read(reference);a=annotations(annotation,ref)
    fg,parts,evidence=reference_masks(ref,a,Path(annotation).parent)
    folder=Path(render_dir);out=Path(output);out.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((folder/'render-record.json').read_text())
    model=read(folder/'silhouette_front.png')
    mm=(model[:,:,3]>127).astype(np.uint8)*255 if model.shape[2]==4 else (model[:,:,0]>127).astype(np.uint8)*255
    h,w=fg.shape
    if mm.shape!=fg.shape: raise ValueError('Render/reference canvas differs; fix camera/render configuration')
    transform,reg=align(fg,mm,alignment)
    warp=lambda im,nearest=False:cv2.warpAffine(im,transform,(w,h),flags=cv2.INTER_NEAREST if nearest else cv2.INTER_LINEAR)
    mm=warp(mm,True);height=cv2.boundingRect(fg)[3]
    beauty=warp(read(folder/'beauty_front.png'));albedo=warp(read(folder/'albedo_front.png'))
    labels=warp(read(folder/'labels_front.png'),True)
    results={}
    for name,item in evidence.items():
        if name not in parts:results[name]=item;continue
        ids=manifest.get('part_colors',{}).get(name)
        if ids is None:results[name]={'status':'not_evaluable','reason':'No render part ID','confidence':item['confidence']};continue
        bgr=np.asarray(ids[::-1],np.float32)
        m=(np.linalg.norm(labels[:,:,:3].astype(np.float32)-bgr,axis=2)<20).astype(np.uint8)*255
        if labels.shape[2]==4:m[labels[:,:,3]<127]=0
        cv2.imwrite(str(out/(name+'-reference-mask.png')),parts[name]);cv2.imwrite(str(out/(name+'-model-mask.png')),m)
        box1=cv2.boundingRect(parts[name]);box2=cv2.boundingRect(m) if np.any(m) else None
        results[name]={**item,'iou':iou(parts[name],m),'boundary_distance':boundary_distance(parts[name],m,height),'reference_bbox':list(box1),'model_bbox':list(box2) if box2 else None,'color':color_delta(ref,albedo,parts[name],m)}
    landmarks=landmark_measurements(a.get('landmarks',{}),manifest.get('landmarks_px',{}),transform,w,h,height)
    errors=[p['error_normalized'] for p in landmarks if p['status']=='measured']
    report={'schema_version':1,'global':{'iou':iou(fg,mm),'boundary_distance':boundary_distance(fg,mm,height)},'alignment':reg,'components':results,'landmarks':{'items':landmarks,'mean':float(np.mean(errors)) if errors else None,'max':max(errors) if errors else None,'status':'measured' if errors else 'not_evaluable'},'normalization_height_px':height,'reference':str(Path(reference).resolve()),'render_record':manifest,'unmeasured':['3D shape accuracy from front image','hidden geometry fidelity','intrinsic reference material reflectance'],'confidence_policy':'Only supplied masks/polygons >=0.7; no inferred component score.'}
    base=ref[:,:,:3].copy()
    if ref.shape[2]==4:base=np.where(ref[:,:,3:4]>127,base,240).astype('uint8')
    shown=beauty[:,:,:3].copy()
    if beauty.shape[2]==4:shown=np.where(beauty[:,:,3:4]>127,shown,240).astype('uint8')
    if landmarks:
        image_path = out / 'landmark-review-front.png'
        clay_path = folder / 'clay_front.png'
        review_model = shown
        model_title = "REGISTERED MODEL"
        if clay_path.is_file():
            clay = warp(read(clay_path))
            review_model = clay[:, :, :3]
            if clay.shape[2] == 4:
                review_model = np.where(clay[:, :, 3:4] > 127, review_model, 240).astype('uint8')
            model_title = "REGISTERED CLAY"
        if not cv2.imwrite(str(image_path), landmark_review_image(base, review_model, landmarks, model_title)):
            raise OSError(f"Cannot write landmark review: {image_path}")
        report['landmarks']['review_image'] = image_path.name
    overlay=cv2.addWeighted(base,.5,shown,.5,0)
    cv2.drawContours(overlay,cv2.findContours(fg,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0],-1,(255,200,0),1)
    cv2.drawContours(overlay,cv2.findContours(mm,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0],-1,(180,0,255),1)
    for p in landmarks:
        if p['status']=='measured':cv2.line(overlay,tuple(np.rint(p['reference_px']).astype(int)),tuple(np.rint(p['render_px']).astype(int)),(0,0,255),1)
    heat=np.full((h,w,3),240,np.uint8);heat[(fg>0)&(mm==0)]=(40,40,235);heat[(fg==0)&(mm>0)]=(230,120,25);heat[(fg>0)&(mm>0)]=(165,195,165)
    for name,im in [('overlay_front.png',overlay),('difference_heatmap.png',heat),('reference.png',base)]:cv2.imwrite(str(out/name),im)
    report['input_hashes']={'reference_sha256':hashlib.sha256(Path(reference).read_bytes()).hexdigest(),'annotation_sha256':hashlib.sha256(Path(annotation).read_bytes()).hexdigest(),'part_masks_sha256':{name:hashlib.sha256(mask.tobytes()).hexdigest() for name,mask in parts.items()}}
    (out/'metrics.json').write_text(json.dumps(report,indent=2));return report


def compare(before,after):
    out={'global_iou':after['global']['iou']-before['global']['iou'],'components':{}}
    for name,p in after['components'].items():
        q=before['components'].get(name,{})
        if 'iou' in p and 'iou' in q:out['components'][name]=p['iou']-q['iou']
    return out
