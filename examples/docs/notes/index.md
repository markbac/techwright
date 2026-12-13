# Notes

Alice's notes on the sensor node, in the four folders of Projects, Areas, Resources and Archive (PARA):

- Projects: work with a goal and an end, in `projects/`, such as [[field-trial|the field trial]].
- Areas: what Alice looks after, in `areas/`, such as [[test-rig|the test rig]].
- Resources: topics of interest, in `resources/`, such as [[mqtt-over-tls|MQTT over TLS]].
- Archive: finished projects, in `archive/`, such as [[first-release|the first release]].

The projects still open, and the tasks still to do:

```query
pages from "projects" where status != "done"
order by due
show title, status, due
```

```query
tasks from "projects" where done = false
show text, page
```
