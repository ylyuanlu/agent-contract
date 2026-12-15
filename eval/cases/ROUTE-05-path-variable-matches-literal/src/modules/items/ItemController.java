package demo;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class ItemController {

    /**
     * 后端这一段是路径变量：前端传任何值都命中同一个接口。
     * 前端把值写死成 42 时，字面量比对会把它报成"后端没这个接口"。
     */
    @GetMapping("/{id}/detail")
    public Object detail() {
        return null;
    }
}
