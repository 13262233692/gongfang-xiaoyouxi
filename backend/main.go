package main

import (
	"encoding/json"
	"log"
	"math"
	"math/rand"
	"net/http"
	"sync"
	"time"

	"github.com/gorilla/websocket"
)

var upgrader = websocket.Upgrader{
	CheckOrigin: func(r *http.Request) bool { return true },
}

type Bullet struct {
	ID int     `json:"id"`
	X  float64 `json:"x"`
	Y  float64 `json:"y"`
	VX float64 `json:"vx"`
	VY float64 `json:"vy"`
}

type Traffic struct {
	ID    int     `json:"id"`
	X     float64 `json:"x"`
	Y     float64 `json:"y"`
	Speed float64 `json:"speed"`
	Type  string  `json:"type"`
	HP    int     `json:"hp"`
	MaxHP int     `json:"max_hp"`
	Size  float64 `json:"size"`
	Color string  `json:"color"`
	CPU   float64 `json:"-"`
	Mem   float64 `json:"-"`
	Score int     `json:"-"`
}

type Effect struct {
	X        float64 `json:"x"`
	Y        float64 `json:"y"`
	Type     string  `json:"type"`
	Frame    int     `json:"frame"`
	MaxFrame int     `json:"max_frame"`
	Color    string  `json:"color,omitempty"`
}

type HPAState struct {
	CPU      float64 `json:"cpu"`
	Memory   float64 `json:"memory"`
	Pods     int     `json:"pods"`
	MaxPods  int     `json:"max_pods"`
	Critical bool    `json:"critical"`
	Scaling  bool    `json:"scaling"`
}

type SOPLine struct {
	Type    string `json:"type"`
	Content string `json:"content"`
	Step    int    `json:"step"`
}

type GameState struct {
	mu           sync.Mutex
	PlayerY      float64   `json:"player_y"`
	PlayerHP     int       `json:"player_hp"`
	Bullets      []Bullet  `json:"bullets"`
	Traffic      []Traffic `json:"traffic"`
	HPA          HPAState  `json:"hpa"`
	Score        int       `json:"score"`
	Wave         int       `json:"wave"`
	WaveName     string    `json:"wave_name"`
	WaveProgress float64   `json:"wave_progress"`
	GameOver     bool      `json:"game_over"`
	Effects      []Effect  `json:"effects"`
	Combo        int       `json:"combo"`
	MaxCombo     int       `json:"max_combo"`
	LogLines     []string  `json:"log_lines"`
	SOPHistory   []SOPLine `json:"sop_history"`
	SOPCurrent   []SOPLine `json:"sop_current"`
	SOPAnimStep  int       `json:"sop_anim_step"`
	SOPActive    bool      `json:"sop_active"`

	nextID         int
	waveConfig     WaveConfig
	waveSpawned    int
	waveDestroyed  int
	spawnTimer     int
	cycle          int
	scaleUpTimer   int
	scaleDownTimer int
	criticalTimer  int
	bulletIDs      map[int]bool
	sopCounter     int
}

type TrafficType struct {
	Name      string  `json:"-"`
	HP        int     `json:"hp"`
	Size      float64 `json:"size"`
	Color     string  `json:"color"`
	CPUImpact float64 `json:"-"`
	MemImpact float64 `json:"-"`
	Score     int     `json:"-"`
}

var trafficTypes = map[string]TrafficType{
	"http": {Name: "http", HP: 1, Size: 12, Color: "#00ff88", CPUImpact: 2.0, MemImpact: 1.0, Score: 10},
	"api":  {Name: "api", HP: 2, Size: 16, Color: "#ffaa00", CPUImpact: 4.0, MemImpact: 2.0, Score: 25},
	"db":   {Name: "db", HP: 3, Size: 22, Color: "#ff6600", CPUImpact: 8.0, MemImpact: 5.0, Score: 50},
	"ddos": {Name: "ddos", HP: 1, Size: 8, Color: "#ff0044", CPUImpact: 3.0, MemImpact: 0.5, Score: 15},
	"ws":   {Name: "ws", HP: 2, Size: 14, Color: "#aa44ff", CPUImpact: 5.0, MemImpact: 3.0, Score: 30},
}

type WaveConfig struct {
	Number    int
	Name      string
	Count     int
	Types     []string
	MinSpeed  float64
	MaxSpeed  float64
	SpawnRate int
}

func getWaveConfigs(cycle int) []WaveConfig {
	extra := cycle * 10
	return []WaveConfig{
		{1, "正常流量", 15 + extra, []string{"http"}, 1.5, 2.5, max(20-cycle*2, 3)},
		{2, "API 涌入", 20 + extra, []string{"http", "api"}, 1.8, 3.0, max(18-cycle*2, 3)},
		{3, "数据库风暴", 25 + extra, []string{"http", "api", "db"}, 1.5, 3.5, max(15-cycle*2, 3)},
		{4, "DDoS 攻击!", 35 + extra, []string{"ddos", "http", "api"}, 2.5, 5.0, max(8-cycle, 3)},
		{5, "全面攻势", 50 + extra, []string{"http", "api", "db", "ddos", "ws"}, 2.0, 4.5, max(6-cycle, 3)},
	}
}

func newGameState() *GameState {
	g := &GameState{
		PlayerY:  350,
		PlayerHP: 10,
		Bullets:  []Bullet{},
		Traffic:  []Traffic{},
		HPA: HPAState{
			CPU:     15,
			Memory:  20,
			Pods:    2,
			MaxPods: 10,
		},
		Score:     0,
		Wave:      1,
		WaveName:  "正常流量",
		GameOver:  false,
		Effects:   []Effect{},
		Combo:     0,
		MaxCombo:  0,
		LogLines:  []string{},
		nextID:    1,
		bulletIDs: make(map[int]bool),
		cycle:     0,
	}
	configs := getWaveConfigs(0)
	g.waveConfig = configs[0]
	g.waveSpawned = 0
	g.waveDestroyed = 0
	g.spawnTimer = 0
	g.addLog("System initialized. Cluster online.")
	g.addLog("Wave 1: 正常流量 incoming!")
	return g
}

func (g *GameState) addLog(msg string) {
	g.LogLines = append(g.LogLines, msg)
	if len(g.LogLines) > 5 {
		g.LogLines = g.LogLines[len(g.LogLines)-5:]
	}
}

func (g *GameState) addSOPStep(stepType, content string) {
	g.sopCounter++
	line := SOPLine{
		Type:    stepType,
		Content: content,
		Step:    g.sopCounter,
	}
	g.SOPCurrent = append(g.SOPCurrent, line)
	if len(g.SOPCurrent) > 80 {
		g.SOPCurrent = g.SOPCurrent[len(g.SOPCurrent)-80:]
	}
}

func (g *GameState) triggerALBSOP(trafficType string, combo int) {
	g.SOPActive = true
	g.SOPAnimStep = 0

	g.addSOPStep("prompt", "root@open-claw-alb-01:~# ")
	g.addSOPStep("command", "alb-sop --trigger "+trafficType)
	g.addSOPStep("info", "[ALB] Auto SOP triggered by traffic type: "+trafficType)
	g.addSOPStep("info", "[ALB] Initiating traffic mitigation sequence...")

	g.addSOPStep("prompt", "root@open-claw-alb-01:~# ")
	g.addSOPStep("command", "albctl --list-listener-rules --all")
	g.addSOPStep("output", "Listing ALB listener rules for production cluster...")
	g.addSOPStep("output", "  Rule #1:  Path=/api/*    TargetGroup=api-main     Priority=10")
	g.addSOPStep("output", "  Rule #2:  Path=/db/*     TargetGroup=db-primary   Priority=20")
	g.addSOPStep("output", "  Rule #3:  Path=/ws/*     TargetGroup=ws-backend   Priority=30")
	g.addSOPStep("output", "  Rule #4:  Path=/*        TargetGroup=web-frontend Priority=99")
	g.addSOPStep("output", "Total: 4 active rules")

	g.addSOPStep("prompt", "root@open-claw-alb-01:~# ")
	g.addSOPStep("command", "albctl --throttle --type "+trafficType+" --level "+itoa(min(95, 50+combo*5))+"%")
	g.addSOPStep("output", "Applying rate limiting to "+trafficType+" traffic...")
	g.addSOPStep("output", "  Throttle level: "+itoa(min(95, 50+combo*5))+"%")
	g.addSOPStep("output", "  Target: "+trafficType+"-target-group")
	g.addSOPStep("output", "  Bucket size: 1000 req/sec")
	g.addSOPStep("success", "[OK] Rate limit applied successfully")

	g.addSOPStep("prompt", "root@open-claw-alb-01:~# ")
	g.addSOPStep("command", "albctl --enable-waf --profile=ddos-mitigation")
	g.addSOPStep("output", "Enabling WAF protection with DDoS mitigation profile...")
	g.addSOPStep("output", "  Rule set: OWASP Top 10 + Custom")
	g.addSOPStep("output", "  Geo-IP blocking: enabled")
	g.addSOPStep("output", "  Rate-based blocking: enabled")
	g.addSOPStep("success", "[OK] WAF protection activated")

	g.addSOPStep("prompt", "root@open-claw-alb-01:~# ")
	g.addSOPStep("command", "albctl --scale-out --min-capacity "+itoa(max(2, combo/2))+" --max-capacity 20")
	g.addSOPStep("output", "Triggering ALB capacity scale-out...")
	g.addSOPStep("output", "  Minimum capacity: "+itoa(max(2, combo/2)))
	g.addSOPStep("output", "  Maximum capacity: 20")
	g.addSOPStep("output", "  Cross-zone enabled: yes")
	g.addSOPStep("success", "[OK] Scaling initiated")

	g.addSOPStep("prompt", "root@open-claw-alb-01:~# ")
	g.addSOPStep("command", "albctl --status --detailed")
	g.addSOPStep("output", "=== ALB Status ===")
	g.addSOPStep("output", "  Name: production-public-alb")
	g.addSOPStep("output", "  Status: ACTIVE")
	g.addSOPStep("output", "  Instances: "+itoa(max(2, combo/2))+" (scaling to 8)")
	g.addSOPStep("output", "  WAF: ENABLED (ddos-mitigation)")
	g.addSOPStep("output", "  Rate Limit: "+itoa(min(95, 50+combo*5))+"% on "+trafficType)
	g.addSOPStep("output", "  Request Count: 1,847,293 (↓ 45% from peak)")
	g.addSOPStep("output", "  Error Rate: 0.02% (↓ 98%)")
	g.addSOPStep("success", "[OK] ALB mitigation SOP completed successfully")

	g.addSOPStep("prompt", "root@open-claw-alb-01:~# ")
	g.addSOPStep("command", "echo $?")
	g.addSOPStep("output", "0")
}

func (g *GameState) nextID_() int {
	g.nextID++
	return g.nextID
}

func (g *GameState) shoot(targetX, targetY float64) {
	if g.GameOver {
		return
	}
	px := 80.0
	py := g.PlayerY
	dx := targetX - px
	dy := targetY - py
	dist := math.Sqrt(dx*dx + dy*dy)
	if dist < 1 {
		dist = 1
	}
	speed := 12.0
	vx := dx / dist * speed
	vy := dy / dist * speed
	bid := g.nextID_()
	g.Bullets = append(g.Bullets, Bullet{
		ID: bid,
		X:  px + 20,
		Y:  py,
		VX: vx,
		VY: vy,
	})
	g.bulletIDs[bid] = true
	g.Effects = append(g.Effects, Effect{
		X:        px + 20,
		Y:        py,
		Type:     "muzzle",
		Frame:    0,
		MaxFrame: 8,
	})
}

func (g *GameState) move(playerY float64) {
	if g.GameOver {
		return
	}
	if playerY < 20 {
		playerY = 20
	}
	if playerY > 680 {
		playerY = 680
	}
	g.PlayerY = playerY
}

func (g *GameState) restart() {
	g.PlayerY = 350
	g.PlayerHP = 10
	g.Bullets = []Bullet{}
	g.Traffic = []Traffic{}
	g.HPA = HPAState{CPU: 15, Memory: 20, Pods: 2, MaxPods: 10}
	g.Score = 0
	g.Wave = 1
	g.WaveName = "正常流量"
	g.WaveProgress = 0
	g.GameOver = false
	g.Effects = []Effect{}
	g.Combo = 0
	g.MaxCombo = 0
	g.LogLines = []string{}
	g.nextID = 1
	g.bulletIDs = make(map[int]bool)
	g.cycle = 0
	g.waveSpawned = 0
	g.waveDestroyed = 0
	g.spawnTimer = 0
	g.scaleUpTimer = 0
	g.scaleDownTimer = 0
	g.criticalTimer = 0
	g.waveConfig = getWaveConfigs(0)[0]
	g.addLog("System restarted. Cluster online.")
	g.addLog("Wave 1: 正常流量 incoming!")
}

func (g *GameState) spawnTraffic() {
	if g.waveSpawned >= g.waveConfig.Count {
		return
	}
	g.spawnTimer++
	if g.spawnTimer < g.waveConfig.SpawnRate {
		return
	}
	g.spawnTimer = 0

	ttypeName := g.waveConfig.Types[rand.Intn(len(g.waveConfig.Types))]
	tt := trafficTypes[ttypeName]
	speed := g.waveConfig.MinSpeed + rand.Float64()*(g.waveConfig.MaxSpeed-g.waveConfig.MinSpeed)

	t := Traffic{
		ID:    g.nextID_(),
		X:     1220,
		Y:     50 + rand.Float64()*580,
		Speed: speed,
		Type:  ttypeName,
		HP:    tt.HP,
		MaxHP: tt.HP,
		Size:  tt.Size,
		Color: tt.Color,
		CPU:   tt.CPUImpact,
		Mem:   tt.MemImpact,
		Score: tt.Score,
	}
	g.Traffic = append(g.Traffic, t)
	g.waveSpawned++
}

func (g *GameState) updateBullets() {
	newBullets := make([]Bullet, 0, len(g.Bullets))
	for _, b := range g.Bullets {
		b.X += b.VX
		b.Y += b.VY
		if b.X > 1250 || b.X < -50 || b.Y < -50 || b.Y > 750 {
			delete(g.bulletIDs, b.ID)
			continue
		}
		newBullets = append(newBullets, b)
	}
	g.Bullets = newBullets
}

func (g *GameState) updateTraffic() {
	newTraffic := make([]Traffic, 0, len(g.Traffic))
	for _, t := range g.Traffic {
		t.X -= t.Speed
		if t.X <= 60 {
			g.HPA.CPU += t.CPU
			g.HPA.Memory += t.Mem
			g.Combo = 0
			g.Effects = append(g.Effects, Effect{
				X:        60,
				Y:        t.Y,
				Type:     "hit_cluster",
				Frame:    0,
				MaxFrame: 15,
			})
			g.addLog("ALERT: " + t.Type + " breached cluster!")
			continue
		}
		newTraffic = append(newTraffic, t)
	}
	g.Traffic = newTraffic
}

func (g *GameState) checkCollisions() {
	newBullets := make([]Bullet, 0, len(g.Bullets))
	newTraffic := make([]Traffic, 0, len(g.Traffic))

	for _, b := range g.Bullets {
		hit := false
		for i := range g.Traffic {
			t := &g.Traffic[i]
			dx := b.X - t.X
			dy := b.Y - t.Y
			dist := math.Sqrt(dx*dx + dy*dy)
			if dist < t.Size+4 {
				t.HP--
				hit = true
				if t.HP <= 0 {
					g.Combo++
					if g.Combo > g.MaxCombo {
						g.MaxCombo = g.Combo
					}
					multiplier := 1.0 + float64(g.Combo)*0.1
					g.Score += int(float64(t.Score) * multiplier)
					g.waveDestroyed++
					g.Effects = append(g.Effects, Effect{
						X:        t.X,
						Y:        t.Y,
						Type:     "destroy",
						Frame:    0,
						MaxFrame: 20,
						Color:    t.Color,
					})
					if g.Combo > 1 {
						g.addLog("Combo x" + itoa(g.Combo) + "! " + t.Type + " destroyed")
					} else {
						g.addLog(t.Type + " neutralized. +" + itoa(t.Score) + "pts")
					}
					if g.Combo == 1 || g.Combo%5 == 0 || t.Type == "ddos" || t.Type == "db" {
						g.triggerALBSOP(t.Type, g.Combo)
					}
					t.HP = -1
				} else {
					g.Effects = append(g.Effects, Effect{
						X:        b.X,
						Y:        b.Y,
						Type:     "hit",
						Frame:    0,
						MaxFrame: 10,
					})
				}
				break
			}
		}
		if !hit {
			newBullets = append(newBullets, b)
		} else {
			delete(g.bulletIDs, b.ID)
		}
	}

	for _, t := range g.Traffic {
		if t.HP > 0 {
			newTraffic = append(newTraffic, t)
		}
	}

	g.Bullets = newBullets
	g.Traffic = newTraffic
}

func (g *GameState) updateHPA() {
	pods := float64(g.HPA.Pods)
	g.HPA.CPU -= 0.1 * pods
	g.HPA.Memory -= 0.05 * pods
	if g.HPA.CPU < 0 {
		g.HPA.CPU = 0
	}
	if g.HPA.Memory < 0 {
		g.HPA.Memory = 0
	}
	if g.HPA.CPU > 100 {
		g.HPA.CPU = 100
	}
	if g.HPA.Memory > 100 {
		g.HPA.Memory = 100
	}

	g.scaleUpTimer++
	g.scaleDownTimer++

	g.HPA.Scaling = false
	if g.HPA.CPU > 80 && g.HPA.Pods < g.HPA.MaxPods && g.scaleUpTimer >= 90 {
		g.HPA.Pods++
		g.HPA.CPU -= 5
		if g.HPA.CPU < 0 {
			g.HPA.CPU = 0
		}
		g.HPA.Scaling = true
		g.scaleUpTimer = 0
		g.addLog("HPA: Scaling UP -> " + itoa(g.HPA.Pods) + " pods")
	}
	if g.HPA.CPU < 30 && g.HPA.Pods > 2 && g.scaleDownTimer >= 150 {
		g.HPA.Pods--
		g.HPA.Scaling = true
		g.scaleDownTimer = 0
		g.addLog("HPA: Scaling DOWN -> " + itoa(g.HPA.Pods) + " pods")
	}

	g.HPA.Critical = g.HPA.CPU >= 95
	if g.HPA.Critical {
		g.criticalTimer++
		if g.criticalTimer >= 150 {
			g.PlayerHP--
			if g.PlayerHP < 0 {
				g.PlayerHP = 0
			}
			g.addLog("CRITICAL: Cluster overload! HP -1")
			g.criticalTimer = 0
		}
	} else {
		g.criticalTimer = 0
	}
}

func (g *GameState) updateWaveProgress() {
	if g.waveConfig.Count == 0 {
		return
	}
	g.WaveProgress = float64(g.waveDestroyed) / float64(g.waveConfig.Count)
	if g.waveDestroyed >= g.waveConfig.Count && g.waveSpawned >= g.waveConfig.Count {
		configs := getWaveConfigs(g.cycle)
		if g.Wave < 5 {
			g.Wave++
			g.waveConfig = configs[g.Wave-1]
			g.waveSpawned = 0
			g.waveDestroyed = 0
			g.spawnTimer = 0
			g.WaveProgress = 0
			g.addLog("Wave " + itoa(g.Wave) + ": " + g.waveConfig.Name + " incoming!")
		} else {
			g.cycle++
			g.Wave = 1
			g.waveConfig = getWaveConfigs(g.cycle)[0]
			g.waveSpawned = 0
			g.waveDestroyed = 0
			g.spawnTimer = 0
			g.WaveProgress = 0
			g.addLog("Cycle " + itoa(g.cycle+1) + " beginning! Wave 1: " + g.waveConfig.Name)
		}
		g.WaveName = g.waveConfig.Name
	}
}

func (g *GameState) updateEffects() {
	newEffects := make([]Effect, 0, len(g.Effects))
	for _, e := range g.Effects {
		e.Frame++
		if e.Frame < e.MaxFrame {
			newEffects = append(newEffects, e)
		}
	}
	g.Effects = newEffects
}

func (g *GameState) checkGameOver() {
	if g.HPA.CPU >= 100 || g.PlayerHP <= 0 {
		g.GameOver = true
		g.addLog("CLUSTER OVERLOADED! Game Over.")
	}
}

func (g *GameState) tick() {
	g.mu.Lock()
	defer g.mu.Unlock()

	if g.GameOver {
		return
	}

	g.spawnTraffic()
	g.updateBullets()
	g.checkCollisions()
	g.updateTraffic()
	g.updateHPA()
	g.updateWaveProgress()
	g.updateEffects()
	g.checkGameOver()
}

type ClientMessage struct {
	Action  string  `json:"action"`
	TargetX float64 `json:"target_x,omitempty"`
	TargetY float64 `json:"target_y,omitempty"`
	PlayerY float64 `json:"player_y,omitempty"`
}

type Hub struct {
	mu      sync.Mutex
	clients map[*Client]bool
	game    *GameState
}

func newHub() *Hub {
	return &Hub{
		clients: make(map[*Client]bool),
		game:    newGameState(),
	}
}

func (h *Hub) register(c *Client) {
	h.mu.Lock()
	h.clients[c] = true
	h.mu.Unlock()
}

func (h *Hub) unregister(c *Client) {
	h.mu.Lock()
	delete(h.clients, c)
	h.mu.Unlock()
}

func (h *Hub) broadcast() {
	h.game.mu.Lock()
	state, _ := json.Marshal(h.game)
	h.game.mu.Unlock()

	h.mu.Lock()
	clients := make([]*Client, 0, len(h.clients))
	for c := range h.clients {
		clients = append(clients, c)
	}
	h.mu.Unlock()

	for _, c := range clients {
		select {
		case c.send <- state:
		default:
			go c.close()
		}
	}
}

type Client struct {
	hub  *Hub
	conn *websocket.Conn
	send chan []byte
}

func (c *Client) close() {
	c.hub.unregister(c)
	c.conn.Close()
}

func (c *Client) readPump() {
	defer func() {
		c.hub.unregister(c)
		c.conn.Close()
	}()

	c.conn.SetReadLimit(512)
	c.conn.SetReadDeadline(time.Now().Add(60 * time.Second))
	c.conn.SetPongHandler(func(string) error {
		c.conn.SetReadDeadline(time.Now().Add(60 * time.Second))
		return nil
	})

	for {
		_, msg, err := c.conn.ReadMessage()
		if err != nil {
			break
		}
		var cm ClientMessage
		if err := json.Unmarshal(msg, &cm); err != nil {
			continue
		}
		c.hub.game.mu.Lock()
		switch cm.Action {
		case "shoot":
			c.hub.game.shoot(cm.TargetX, cm.TargetY)
		case "move":
			c.hub.game.move(cm.PlayerY)
		case "restart":
			c.hub.game.restart()
		}
		c.hub.game.mu.Unlock()
	}
}

func (c *Client) writePump() {
	ticker := time.NewTicker(30 * time.Second)
	defer func() {
		ticker.Stop()
		c.conn.Close()
	}()

	for {
		select {
		case msg, ok := <-c.send:
			c.conn.SetWriteDeadline(time.Now().Add(10 * time.Second))
			if !ok {
				c.conn.WriteMessage(websocket.CloseMessage, []byte{})
				return
			}
			if err := c.conn.WriteMessage(websocket.TextMessage, msg); err != nil {
				return
			}
		case <-ticker.C:
			c.conn.SetWriteDeadline(time.Now().Add(10 * time.Second))
			if err := c.conn.WriteMessage(websocket.PingMessage, nil); err != nil {
				return
			}
		}
	}
}

func serveWs(hub *Hub, w http.ResponseWriter, r *http.Request) {
	conn, err := upgrader.Upgrade(w, r, nil)
	if err != nil {
		log.Println("upgrade error:", err)
		return
	}
	client := &Client{
		hub:  hub,
		conn: conn,
		send: make(chan []byte, 64),
	}
	hub.register(client)

	go client.writePump()
	go client.readPump()
}

func itoa(n int) string {
	if n == 0 {
		return "0"
	}
	s := ""
	neg := false
	if n < 0 {
		neg = true
		n = -n
	}
	for n > 0 {
		s = string(rune('0'+n%10)) + s
		n /= 10
	}
	if neg {
		s = "-" + s
	}
	return s
}

func min(a, b int) int {
	if a < b {
		return a
	}
	return b
}

func max(a, b int) int {
	if a > b {
		return a
	}
	return b
}

func main() {
	hub := newHub()

	ticker := time.NewTicker(33 * time.Millisecond)
	go func() {
		for range ticker.C {
			hub.game.tick()
			hub.broadcast()
		}
	}()

	http.HandleFunc("/ws", func(w http.ResponseWriter, r *http.Request) {
		serveWs(hub, w, r)
	})

	log.Println("Backend server starting on :8080")
	if err := http.ListenAndServe(":8080", nil); err != nil {
		log.Fatal("ListenAndServe: ", err)
	}
}
