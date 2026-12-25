extends SceneTree

func _initialize():
	var audit = load(get_script().resource_path.get_base_dir().path_join("../scripts/gnm_crossings.gd"))
	var target = TriangleMesh.new()
	var built = target.create_from_faces(PackedVector3Array([
		Vector3(-2,-2,0), Vector3(2,-2,0), Vector3(0,2,0)]))
	assert(built)
	var probe = PackedVector3Array([Vector3(0,0,-1), Vector3(0,0,1), Vector3(.5,0,1)])
	assert(audit.crossings(target, probe) == Vector2i(1,0))
	var undo = Transform3D(Basis.IDENTITY, Vector3.UP)
	assert(audit.crossings(target, probe, undo, .5) == Vector2i(0,1))
	probe[0].z = -.0005
	assert(audit.crossings(target, probe) == Vector2i.ZERO)
	probe[0].z = 1
	assert(audit.crossings(target, probe) == Vector2i.ZERO)
	print("PASS free hits, seam space, endpoint tolerance and separation")
	quit()
