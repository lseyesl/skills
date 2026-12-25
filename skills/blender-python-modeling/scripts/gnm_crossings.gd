extends RefCounted
## Offline Godot 4 debug checks. Inputs must share the same length units and frame.
## Points are triangle triples. x = free cloth hits, y = intentional seam candidates.
## Sleeve partition uses dot-separated bone stems and named skin binds.

# Count triangles with an edge crossing more than epsilon from a seam vertex.
# Return free fabric and waistband counts separately in pelvis rest space.
static func crossings(body,points,to_rest=Transform3D.IDENTITY,waist=INF,epsilon=.001):
	assert(epsilon>=0 and points.size()%3==0)
	var hits=Vector2i.ZERO
	for i in range(0,points.size(),3):
		for j in 3:
			var a=points[i+j]
			var b=points[i+(j+1)%3]
			var d=(b-a).normalized()*epsilon
			if a.distance_to(b)<=2*epsilon:continue
			var hit=body.intersect_segment(a+d,b-d)
			if hit:
				if (to_rest*hit.position).y>=waist:hits.y+=1
				else:hits.x+=1
				break
	return hits

# Identify sleeve triangles by their actual helper weights. Adjacent arms and
# hands are not torso targets. Cache the index lists once per character.
static func sleeve_regions(face, helper="Sleeve", exclude=["upper_arm","forearm","hand","fingers"], threshold=.01):
	var regions=[]
	var count=0
	for surface in face.mesh.get_surface_count():
		var a=face.mesh.surface_get_arrays(surface)
		var stride=8 if face.mesh.surface_get_format(surface) & Mesh.ARRAY_FLAG_USE_8_BONE_WEIGHTS else 4
		var labels=PackedByteArray()
		for i in a[Mesh.ARRAY_VERTEX].size():
			var label=0
			for j in stride:
				if a[Mesh.ARRAY_WEIGHTS][i*stride+j]<threshold:continue
				var bone=String(face.skin.get_bind_name(a[Mesh.ARRAY_BONES][i*stride+j])).get_slice(".",0)
				if bone==helper:label=2
				elif bone in exclude:label=maxi(label,1)
			labels.append(label)
		var ids=a[Mesh.ARRAY_INDEX]
		if ids==null or ids.is_empty(): ids=range(labels.size())
		var sleeves=PackedInt32Array()
		var trunk=PackedInt32Array()
		for i in range(0,ids.size(),3):
			var tag=maxi(labels[ids[i]],maxi(labels[ids[i+1]],labels[ids[i+2]]))
			if tag==1:continue
			var dst=sleeves if tag==2 else trunk
			for j in 3:dst.append(ids[i+j])
		count+=sleeves.size()
		regions.append([sleeves,trunk])
	assert(count>0)
	return regions

static func sleeve_hits(mesh,regions,epsilon=.001):
	var data=[PackedVector3Array(),PackedVector3Array()]
	for i in regions.size():
		var vertices=mesh.surface_get_arrays(i)[Mesh.ARRAY_VERTEX]
		for k in 2:
			for idx in regions[i][k]:data[k].append(vertices[idx])
	var torso=TriangleMesh.new()
	var built=torso.create_from_faces(data[1])
	assert(built)
	return crossings(torso,data[0],Transform3D.IDENTITY,INF,epsilon).x


# Mesh instance -> triangle triples in the reference node's local space.
# Optional rest indices select only the garment in a packed accessory surface.
static func posed_faces(part, reference, indices=null, surface=0):
	var mesh=part.bake_mesh_from_current_skeleton_pose()
	var points=PackedVector3Array()
	if indices==null:
		points=mesh.get_faces()
	else:
		var vertices=mesh.surface_get_arrays(surface)[Mesh.ARRAY_VERTEX]
		for i in indices:
			points.append(vertices[i])
	assert(not points.is_empty() and points.size()%3==0)
	return (reference.global_transform.affine_inverse()*part.global_transform)*points


# Call after frame_post_draw. Supply loose triangles in rig space.
# Counts: fitted against body, free against body + panel, seam candidates, cuffs.
static func check_pose(rig, body, panel, regions, loose=PackedVector3Array(),
		pelvis="pelvis", waist=INF, epsilon=.001):
	var skin=posed_faces(body,rig)
	var patch=posed_faces(panel,rig)
	var target=TriangleMesh.new()
	var ok=target.create_from_faces(skin)
	assert(ok)
	var fitted=crossings(target,patch,Transform3D.IDENTITY,INF,epsilon)
	var counts=Vector2i.ZERO
	if not loose.is_empty():
		skin.append_array(patch)
		ok=target.create_from_faces(skin)
		assert(ok)
		var undo=Transform3D.IDENTITY
		if waist!=INF:
			var hip=rig.find_bone(pelvis)
			assert(hip>=0)
			undo=rig.get_bone_global_rest(hip)*rig.get_bone_global_pose(hip).affine_inverse()
		counts=crossings(target,loose,undo,waist,epsilon)
	var cuffs=0
	if not regions.is_empty():
		cuffs=sleeve_hits(body.bake_mesh_from_current_skeleton_pose(),regions,epsilon)
	return Vector4i(fitted.x,counts.x,counts.y,cuffs)
